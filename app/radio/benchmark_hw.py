"""CPU-only hardware benchmark for all 4 Radio Network KPI anomaly detectors.

Measures real inference latency on 50-cell and 1,000-cell 15-minute ROP batches,
serialized model size (MB via joblib), and peak inference memory (MB via tracemalloc)
strictly on CPU (no GPU).

Run via:
    python -m app.radio.benchmark_hw
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import subprocess
import tempfile
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import joblib
import numpy as np
import sklearn

from app.radio.detectors import build_default_detectors
from app.radio.features import RadioFeaturePipeline, time_split
from app.radio.simulate import generate_radio_kpis

DEFAULT_HW_REPORT_JSON = Path("reports/radio_hw_benchmark.json")
DEFAULT_HW_REPORT_MD = Path("reports/radio_hw_benchmark.md")


def _detect_cpu_model() -> str:
    """Return a clean human-readable CPU identifier across macOS, Linux, and Windows."""
    sys_name = platform.system()
    if sys_name == "Darwin":
        try:
            out = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            ).strip()
            if out:
                return out
        except Exception:
            pass
    elif sys_name == "Linux":
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.exists():
            for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.lower().startswith("model name"):
                    parts = line.split(":", 1)
                    if len(parts) == 2 and parts[1].strip():
                        return parts[1].strip()
    return platform.processor() or platform.machine() or "Unknown CPU"


def _make_batch(X_source: np.ndarray, n_rows: int) -> np.ndarray:
    """Slice or tile `X_source` into a contiguous float64 batch of exact shape `(n_rows, n_features)`."""
    if len(X_source) >= n_rows:
        return np.ascontiguousarray(X_source[:n_rows], dtype=np.float64)
    reps = int(np.ceil(n_rows / max(len(X_source), 1)))
    tiled = np.tile(X_source, (reps, 1))
    return np.ascontiguousarray(tiled[:n_rows], dtype=np.float64)


def _measure_latency_ms(fn: Callable[[], Any], n_warmup: int = 5, n_repeats: int = 30) -> dict[str, float]:
    """Measure median, p95, and mean wall-clock latency in milliseconds."""
    for _ in range(n_warmup):
        fn()
    samples_ms: list[float] = []
    for _ in range(n_repeats):
        t0 = time.perf_counter()
        fn()
        samples_ms.append((time.perf_counter() - t0) * 1000.0)
    arr = np.asarray(samples_ms, dtype=np.float64)
    return {
        "median_ms": round(float(np.median(arr)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "mean_ms": round(float(np.mean(arr)), 3),
    }


def _measure_peak_memory_mb(fn: Callable[[], Any]) -> float:
    """Measure peak Python/NumPy heap allocation during a single inference call (MB)."""
    gc.collect()
    tracemalloc.start()
    try:
        fn()
        _, peak_bytes = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return round(float(peak_bytes) / (1024.0 * 1024.0), 4)


def _measure_serialized_size_mb(obj: Any) -> float:
    """Measure uncompressed joblib artifact size on disk in MB."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_path = Path(tmp_dir) / "artifact.pkl"
        joblib.dump(obj, out_path)
        size_bytes = out_path.stat().st_size
    return round(float(size_bytes) / (1024.0 * 1024.0), 4)


def format_hw_markdown(report: dict[str, Any]) -> str:
    """Format CPU-only hardware benchmark results as a Markdown report."""
    env = report["environment"]
    lines = [
        "# Radio Anomaly Detectors — CPU-Only Hardware Benchmark",
        "",
        f"- **Generated (UTC)**: {report['generated_at_utc']}",
        f"- **Device**: `{env['device']}` (`{env['cpu_model']}`, {env['cpu_cores']} logical cores, {env['os']})",
        f"- **Runtime**: Python `{env['python_version']}` · scikit-learn `{env['sklearn_version']}`",
        f"- **Training Set**: {report['n_train_rows']:,} rows (`{report['n_features']}` engineered features)",
        f"- **Shared Feature Pipeline Size**: `{report['pipeline_size_mb']:.4f} MB`",
        f"- **Measurement Protocol**: {report['n_warmup']} warmup + {report['n_repeats']} timed `detector.predict(X)` runs per batch; `joblib.dump` artifact size; `tracemalloc` peak inference memory.",
        "",
        "## Detector Latency, Serialized Size & Peak Inference Memory (CPU-Only)",
        "",
        "| Model | 50-Cell ROP p50 (ms) | 50-Cell ROP p95 (ms) | 1,000-Cell ROP p50 (ms) | 1,000-Cell ROP p95 (ms) | Model Size (MB) | Peak Mem 50-Cell (MB) | Peak Mem 1,000-Cell (MB) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in report["results"]:
        lines.append(
            f"| `{r['model']}` | {r['latency_50_p50_ms']:.3f} | {r['latency_50_p95_ms']:.3f} | "
            f"{r['latency_1000_p50_ms']:.3f} | {r['latency_1000_p95_ms']:.3f} | "
            f"{r['model_size_mb']:.4f} | {r['peak_mem_50_mb']:.4f} | {r['peak_mem_1000_mb']:.4f} |"
        )
    lines.append("")
    return "\n".join(lines)


def run_hardware_benchmark(
    n_cells: int = 50,
    days: int = 14,
    train_days: int = 10,
    contamination: float = 0.02,
    seed: int = 42,
    n_warmup: int = 5,
    n_repeats: int = 30,
    report_json_path: Path | None = DEFAULT_HW_REPORT_JSON,
    report_md_path: Path | None = DEFAULT_HW_REPORT_MD,
) -> dict[str, Any]:
    """Fit all 4 detectors on the chronological training split and benchmark CPU-only inference."""
    df = generate_radio_kpis(
        n_cells=n_cells,
        days=days,
        anomaly_rate=contamination,
        seed=seed,
        train_days=train_days,
    )
    train_df, test_df = time_split(df, train_days=train_days)

    pipeline = RadioFeaturePipeline().fit(train_df)
    X_train = pipeline.transform(train_df)
    X_test = pipeline.transform(test_df, history_df=train_df)

    X_50 = _make_batch(X_test, 50)
    X_1000 = _make_batch(X_test, 1000)
    pipeline_size_mb = _measure_serialized_size_mb(pipeline)

    detectors = build_default_detectors(contamination=contamination, seed=seed)
    results: list[dict[str, Any]] = []

    for det in detectors:
        t0 = time.perf_counter()
        det.fit(X_train, feature_names=pipeline.feature_names_)
        fit_time_sec = round(time.perf_counter() - t0, 3)

        model_size_mb = _measure_serialized_size_mb(det)
        bundle_size_mb = _measure_serialized_size_mb({"pipeline": pipeline, "detector": det})

        lat_50 = _measure_latency_ms(lambda d=det: d.predict(X_50), n_warmup=n_warmup, n_repeats=n_repeats)
        lat_1000 = _measure_latency_ms(lambda d=det: d.predict(X_1000), n_warmup=n_warmup, n_repeats=n_repeats)

        peak_mem_50_mb = _measure_peak_memory_mb(lambda d=det: d.predict(X_50))
        peak_mem_1000_mb = _measure_peak_memory_mb(lambda d=det: d.predict(X_1000))

        results.append(
            {
                "model": det.name,
                "fit_time_sec": fit_time_sec,
                "latency_50_p50_ms": lat_50["median_ms"],
                "latency_50_p95_ms": lat_50["p95_ms"],
                "latency_50_mean_ms": lat_50["mean_ms"],
                "latency_1000_p50_ms": lat_1000["median_ms"],
                "latency_1000_p95_ms": lat_1000["p95_ms"],
                "latency_1000_mean_ms": lat_1000["mean_ms"],
                "model_size_mb": model_size_mb,
                "bundle_size_mb": bundle_size_mb,
                "peak_mem_50_mb": peak_mem_50_mb,
                "peak_mem_1000_mb": peak_mem_1000_mb,
            }
        )

    results.sort(key=lambda r: r["latency_1000_p50_ms"])

    report = {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "environment": {
            "device": "CPU-only (no GPU)",
            "cpu_model": _detect_cpu_model(),
            "cpu_cores": os.cpu_count() or 1,
            "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
            "python_version": platform.python_version(),
            "sklearn_version": sklearn.__version__,
        },
        "n_train_rows": int(len(X_train)),
        "n_features": int(X_train.shape[1]),
        "n_warmup": int(n_warmup),
        "n_repeats": int(n_repeats),
        "pipeline_size_mb": pipeline_size_mb,
        "results": results,
    }
    markdown = format_hw_markdown(report)

    if report_json_path is not None:
        report_json_path.parent.mkdir(parents=True, exist_ok=True)
        report_json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if report_md_path is not None:
        report_md_path.parent.mkdir(parents=True, exist_ok=True)
        report_md_path.write_text(markdown, encoding="utf-8")

    return {"report": report, "markdown": markdown}


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark CPU-only latency, size, and memory for Radio detectors.")
    parser.add_argument("--cells", type=int, default=50, help="Number of cells for training simulation (default: 50)")
    parser.add_argument("--days", type=int, default=14, help="Total simulated days (default: 14)")
    parser.add_argument("--train-days", type=int, default=10, help="Training split days (default: 10)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument("--warmup", type=int, default=5, help="Warmup runs per batch (default: 5)")
    parser.add_argument("--repeats", type=int, default=30, help="Timed runs per batch (default: 30)")
    parser.add_argument("--out-json", type=Path, default=DEFAULT_HW_REPORT_JSON, help="Output JSON path")
    parser.add_argument("--out-md", type=Path, default=DEFAULT_HW_REPORT_MD, help="Output Markdown path")
    args = parser.parse_args()

    out = run_hardware_benchmark(
        n_cells=args.cells,
        days=args.days,
        train_days=args.train_days,
        seed=args.seed,
        n_warmup=args.warmup,
        n_repeats=args.repeats,
        report_json_path=args.out_json,
        report_md_path=args.out_md,
    )
    print(out["markdown"])


if __name__ == "__main__":
    main()
