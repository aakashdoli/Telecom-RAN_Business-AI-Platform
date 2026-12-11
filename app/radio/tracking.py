"""MLflow experiment tracking and confusion matrix visualization for Radio KPI detectors."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
from loguru import logger

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def save_confusion_matrix_plot(
    cm: list[list[int]] | np.ndarray,
    model_name: str,
    out_path: Path,
) -> Path:
    """Render and save a clean 2x2 confusion matrix PNG."""
    cm_arr = np.asarray(cm, dtype=int)
    fig, ax = plt.subplots(figsize=(4.8, 4.0), dpi=140)
    fig.patch.set_facecolor("#0F172A")
    ax.set_facecolor("#0F172A")

    im = ax.imshow(cm_arr, interpolation="nearest", cmap="Blues")
    cbar = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.ax.yaxis.set_tick_params(color="#CBD5E1", labelcolor="#CBD5E1")

    labels = ["Normal (0)", "Anomaly (1)"]
    ax.set_xticks([0, 1])
    ax.set_yticks([0, 1])
    ax.set_xticklabels(labels, color="#E2E8F0", fontsize=9)
    ax.set_yticklabels(labels, color="#E2E8F0", fontsize=9)
    ax.set_xlabel("Predicted Label", color="#94A3B8", fontsize=10, labelpad=8)
    ax.set_ylabel("True Label", color="#94A3B8", fontsize=10, labelpad=8)
    ax.set_title(f"Confusion Matrix — {model_name}", color="#F8FAFC", fontsize=11, pad=10)

    thresh = cm_arr.max() / 2.0 if cm_arr.size else 0.0
    for i in range(cm_arr.shape[0]):
        for j in range(cm_arr.shape[1]):
            val = cm_arr[i, j]
            color = "#0F172A" if val > thresh else "#F8FAFC"
            ax.text(j, i, f"{val:,}", ha="center", va="center", color=color, fontsize=11, fontweight="bold")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_path


def log_detector_run(
    model_name: str,
    params: dict[str, Any],
    metrics: dict[str, Any],
    fit_time_sec: float,
    dataset_source: str,
    tracking_dir: str | Path = "mlruns",
    experiment_name: str = "radio-kpi-anomaly-detection",
) -> str | None:
    """Log detector params, metrics, and confusion matrix PNG to local MLflow store."""
    try:
        import mlflow
    except ImportError:
        logger.warning("MLflow not installed; skipping experiment tracking.")
        return None

    store_path = Path(tracking_dir).resolve()
    store_path.mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(store_path.as_uri())
    mlflow.set_experiment(experiment_name)

    with mlflow.start_run(run_name=model_name) as run:
        mlflow.set_tag("detector", model_name)
        mlflow.set_tag("dataset_source", dataset_source)

        clean_params = {k: str(v) for k, v in params.items()}
        mlflow.log_params(clean_params)

        scalar_metrics = {
            "precision": float(metrics["precision"]),
            "recall": float(metrics["recall"]),
            "f1": float(metrics["f1"]),
            "pr_auc": float(metrics["pr_auc"]),
            "roc_auc": float(metrics["roc_auc"]),
            "fit_time_sec": float(fit_time_sec),
            "n_test": float(metrics["n_test"]),
            "n_true_anomalies": float(metrics["n_true_anomalies"]),
            "n_predicted_anomalies": float(metrics["n_predicted_anomalies"]),
        }
        for atype, rec in metrics.get("per_type_recall", {}).items():
            if rec is not None:
                scalar_metrics[f"recall_{atype}"] = float(rec)

        mlflow.log_metrics(scalar_metrics)

        with tempfile.TemporaryDirectory() as tmp_dir:
            cm_path = Path(tmp_dir) / f"confusion_matrix_{model_name}.png"
            save_confusion_matrix_plot(metrics["confusion_matrix"], model_name, cm_path)
            mlflow.log_artifact(str(cm_path), artifact_path="confusion_matrices")

        return run.info.run_id
