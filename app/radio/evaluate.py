"""End-to-end Radio Network KPI anomaly evaluation, MLflow logging, and artifact export.

Run via:
    python -m app.radio.evaluate
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
from loguru import logger

from app.radio.detectors import build_default_detectors, evaluate_predictions
from app.radio.explain import build_fact_summary, evaluate_cause_match, explain_alert
from app.radio.features import RadioFeaturePipeline, time_split
from app.radio.loader import RadioETLPipeline
from app.radio.simulate import ANOMALY_TYPES, load_or_generate_kpis
from app.radio.tracking import log_detector_run

DEFAULT_MODEL_PATH = Path("models/radio_detector.pkl")
DEFAULT_REPORT_MD = Path("reports/radio_eval.md")
DEFAULT_REPORT_JSON = Path("reports/radio_eval.json")


def format_results_markdown(
    results: list[dict[str, Any]],
    dataset_source: str,
    n_train: int,
    n_test: int,
    n_test_anomalies: int,
    best_model: str,
    cause_eval_detected: dict[str, Any],
    cause_eval_injected: dict[str, Any],
) -> str:
    """Format model comparison, per-anomaly recall, and cause-match metrics as Markdown."""
    lines = [
        "# Radio Network KPI Anomaly Detection — Evaluation Report",
        "",
        f"- **Generated (UTC)**: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"- **Dataset**: `{dataset_source}` (simulated with injected labelled anomalies unless a `--csv` path was supplied)",
        f"- **Chronological Split**: {n_train:,} train rows (first 10 days) / {n_test:,} test rows (last 4 days; {n_test_anomalies:,} true anomalies, {n_test_anomalies / max(n_test, 1) * 100:.2f}%)",
        f"- **Selected Production Model**: `{best_model}` (highest test F1)",
        "",
        "## Detector Comparison (Test Split)",
        "",
        "| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | Fit (s) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        lines.append(
            f"| `{r['model']}` | {r['precision']:.4f} | {r['recall']:.4f} | "
            f"{r['f1']:.4f} | {r['pr_auc']:.4f} | {r['roc_auc']:.4f} | {r['fit_time_sec']:.2f} |"
        )

    lines.extend(
        [
            "",
            "## Recall per Anomaly Type (Test Split)",
            "",
            "| Model | outage | congestion | interference | handover_failure |",
            "|---|---:|---:|---:|---:|",
        ]
    )

    def _fmt_rec(val: Optional[float]) -> str:
        return f"{val:.4f}" if val is not None else "N/A (no fault types in this dataset)"

    for r in results:
        ptr = r["per_type_recall"]
        lines.append(
            f"| `{r['model']}` | {_fmt_rec(ptr.get('outage'))} | {_fmt_rec(ptr.get('congestion'))} | "
            f"{_fmt_rec(ptr.get('interference'))} | {_fmt_rec(ptr.get('handover_failure'))} |"
        )

    explainer_mode = cause_eval_detected.get("mode", "template")
    has_fault_types = any(
        any(r["per_type_recall"].get(t) is not None for t in ANOMALY_TYPES) for r in results
    )
    lines.extend(
        [
            "",
            "## Alert Explanation Mode",
            "",
            f"- **Explainer Mode**: `{explainer_mode}`",
        ]
    )
    if not has_fault_types:
        lines.append(
            "- **Cause-Match Evaluation**: N/A (no fault types in this dataset; binary anomaly label only)."
        )
    elif explainer_mode == "template":
        lines.append(
            "- **Cause-Match Evaluation**: Not reported in offline `template` mode. "
            "The template fallback uses deterministic KPI threshold rules that mirror the simulated fault "
            "definitions, so reporting a match percentage in template mode would be circular. "
            "Set `GEMINI_API_KEY` (or AWS Bedrock credentials) and run `python -m app.radio.evaluate --use-llm` "
            "to measure genuine LLM cause-match accuracy."
        )
    else:
        lines.extend(
            [
                (
                    f"- **On True-Positive Test Alerts ({best_model})**: "
                    f"{cause_eval_detected['matches']}/{cause_eval_detected['evaluated_alerts']} "
                    f"({cause_eval_detected['cause_match_rate'] * 100:.1f}%)"
                ),
                (
                    f"- **On All Injected Test Anomalies**: "
                    f"{cause_eval_injected['matches']}/{cause_eval_injected['evaluated_alerts']} "
                    f"({cause_eval_injected['cause_match_rate'] * 100:.1f}%)"
                ),
                "",
                "| Anomaly Type | Match Rate (True-Positive Alerts) | Match Rate (All Injected Test) |",
                "|---|---:|---:|",
            ]
        )
        for atype in ANOMALY_TYPES:
            r_det = cause_eval_detected["per_type_match_rate"].get(atype, 0.0) * 100.0
            r_inj = cause_eval_injected["per_type_match_rate"].get(atype, 0.0) * 100.0
            lines.append(f"| `{atype}` | {r_det:.1f}% | {r_inj:.1f}% |")

    lines.append("")
    return "\n".join(lines)


def run_evaluation(
    n_cells: int = 50,
    days: int = 14,
    train_days: int = 10,
    anomaly_rate: float = 0.02,
    contamination: float = 0.02,
    seed: int = 42,
    csv_path: Optional[str | Path] = None,
    log_mlflow: bool = True,
    use_llm: bool = False,
    persist_db: bool = True,
    model_path: Path = DEFAULT_MODEL_PATH,
    report_md_path: Path = DEFAULT_REPORT_MD,
    report_json_path: Path = DEFAULT_REPORT_JSON,
) -> dict[str, Any]:
    """Execute the full Radio KPI benchmark pipeline and export reports + model artifact."""
    df, dataset_source = load_or_generate_kpis(
        csv_path=csv_path,
        n_cells=n_cells,
        days=days,
        anomaly_rate=anomaly_rate,
        seed=seed,
    )
    train_df, test_df = time_split(df, train_days=train_days)

    logger.info(
        f"Prepared {dataset_source}: {len(train_df):,} train rows, {len(test_df):,} test rows "
        f"({int(test_df['is_anomaly'].sum()):,} test anomalies)."
    )

    pipeline = RadioFeaturePipeline().fit(train_df)
    X_train = pipeline.transform(train_df)
    X_test = pipeline.transform(test_df, history_df=train_df)

    y_test = test_df["is_anomaly"].to_numpy(dtype=int)
    types_test = test_df["anomaly_type"].to_numpy(dtype=str)

    detectors = build_default_detectors(contamination=contamination, seed=seed)
    results: list[dict[str, Any]] = []
    fitted_detectors: dict[str, Any] = {}
    detector_outputs: dict[str, tuple[np.ndarray, np.ndarray]] = {}

    for det in detectors:
        t0 = time.perf_counter()
        det.fit(X_train, feature_names=pipeline.feature_names_)
        fit_time = time.perf_counter() - t0

        scores = det.score_samples(X_test)
        preds = det.predict(X_test)
        metrics = evaluate_predictions(y_test, preds, scores, types_test)

        run_id = None
        if log_mlflow:
            run_params = {
                "n_cells": n_cells,
                "days": days,
                "train_days": train_days,
                "seed": seed,
                **det.get_params(),
            }
            run_id = log_detector_run(
                model_name=det.name,
                params=run_params,
                metrics=metrics,
                fit_time_sec=fit_time,
                dataset_source=dataset_source,
            )

        record = {
            "model": det.name,
            "precision": metrics["precision"],
            "recall": metrics["recall"],
            "f1": metrics["f1"],
            "pr_auc": metrics["pr_auc"],
            "roc_auc": metrics["roc_auc"],
            "fit_time_sec": round(fit_time, 3),
            "per_type_recall": metrics["per_type_recall"],
            "confusion_matrix": metrics["confusion_matrix"],
            "n_predicted_anomalies": metrics["n_predicted_anomalies"],
            "mlflow_run_id": run_id,
        }
        results.append(record)
        fitted_detectors[det.name] = det
        detector_outputs[det.name] = (scores, preds)

    # Sort by F1 descending, PR-AUC tie-breaker
    results.sort(key=lambda r: (r["f1"], r["pr_auc"]), reverse=True)
    best_model_name = results[0]["model"]
    best_detector = fitted_detectors[best_model_name]
    best_scores, best_preds = detector_outputs[best_model_name]

    # Save trained bundle for FastAPI & Streamlit
    model_path.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "pipeline": pipeline,
        "detector": best_detector,
        "model_name": best_model_name,
        "dataset_source": dataset_source,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    joblib.dump(bundle, model_path)
    logger.success(f"Saved best model bundle ({best_model_name}) to {model_path}")

    # Evaluate explanation cause-match accuracy honestly
    tp_mask = (best_preds == 1) & (y_test == 1)
    cause_eval_detected = evaluate_cause_match(
        alerts_df=test_df.loc[tp_mask],
        pipeline=pipeline,
        scores=best_scores[tp_mask],
        use_llm=use_llm,
    )
    all_anom_mask = y_test == 1
    cause_eval_injected = evaluate_cause_match(
        alerts_df=test_df.loc[all_anom_mask],
        pipeline=pipeline,
        scores=best_scores[all_anom_mask],
        use_llm=use_llm,
    )

    # Build alert payload for DB persistence (all predicted test alerts, highest score first)
    pred_indices = np.where(best_preds == 1)[0]
    score_order = pred_indices[np.argsort(-best_scores[pred_indices])]
    high_cut = float(np.quantile(best_scores[pred_indices], 0.70)) if len(pred_indices) > 0 else 0.0

    alert_records: list[dict[str, Any]] = []
    for idx in score_order:
        row = test_df.iloc[int(idx)]
        score_val = float(best_scores[int(idx)])
        facts = build_fact_summary(row, pipeline=pipeline, anomaly_score=score_val)
        exp = explain_alert(facts, use_llm=use_llm)
        alert_records.append(
            {
                "timestamp": row["timestamp"],
                "cell_id": row["cell_id"],
                "model_name": best_model_name,
                "anomaly_score": round(score_val, 4),
                "severity": "Critical" if score_val >= high_cut else "High",
                "likely_cause": exp.likely_cause,
                "actual_anomaly_type": str(row["anomaly_type"]),
                "top_kpis": facts.top_kpis,
                "explanation": exp.explanation,
                "next_check": exp.next_check,
                "explanation_source": exp.source,
            }
        )

    if persist_db:
        with RadioETLPipeline() as loader:
            loader.load_dataframe(df, replace=True)
            loader.save_alerts(alert_records, replace=True)

    # Write Markdown + JSON reports
    report_md = format_results_markdown(
        results=results,
        dataset_source=dataset_source,
        n_train=len(train_df),
        n_test=len(test_df),
        n_test_anomalies=int(y_test.sum()),
        best_model=best_model_name,
        cause_eval_detected=cause_eval_detected,
        cause_eval_injected=cause_eval_injected,
    )
    report_md_path.parent.mkdir(parents=True, exist_ok=True)
    report_md_path.write_text(report_md, encoding="utf-8")

    summary_payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_source": dataset_source,
        "n_cells": int(df["cell_id"].nunique()),
        "n_train": int(len(train_df)),
        "n_test": int(len(test_df)),
        "n_test_anomalies": int(y_test.sum()),
        "best_model": best_model_name,
        "results": results,
        "cause_eval_detected": cause_eval_detected,
        "cause_eval_injected": cause_eval_injected,
    }
    report_json_path.parent.mkdir(parents=True, exist_ok=True)
    report_json_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    return {"summary": summary_payload, "markdown": report_md}


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Radio Network KPI anomaly detectors.")
    parser.add_argument("--cells", type=int, default=50, help="Number of cells (default: 50)")
    parser.add_argument("--days", type=int, default=14, help="Total days (default: 14)")
    parser.add_argument("--train-days", type=int, default=10, help="Train split days (default: 10)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument("--contamination", type=float, default=0.02, help="Expected anomaly rate")
    parser.add_argument("--csv", type=str, default=None, help="Optional real CSV path")
    parser.add_argument("--no-mlflow", action="store_true", help="Disable MLflow run logging")
    parser.add_argument("--use-llm", action="store_true", help="Use Gemini/Bedrock if API keys are set")
    parser.add_argument("--skip-db", action="store_true", help="Skip persisting CellKPIs and alerts to DB")
    args = parser.parse_args()

    out = run_evaluation(
        n_cells=args.cells,
        days=args.days,
        train_days=args.train_days,
        contamination=args.contamination,
        seed=args.seed,
        csv_path=args.csv,
        log_mlflow=not args.no_mlflow,
        use_llm=args.use_llm,
        persist_db=not args.skip_db,
    )
    print(out["markdown"])


if __name__ == "__main__":
    main()
