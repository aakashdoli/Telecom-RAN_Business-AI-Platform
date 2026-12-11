"""Tests for MLflow experiment logging and confusion matrix plot generation."""

from pathlib import Path

from app.radio.tracking import log_detector_run, save_confusion_matrix_plot


def test_save_confusion_matrix_and_log_mlflow_run(tmp_path: Path):
    cm_file = tmp_path / "cm.png"
    save_confusion_matrix_plot([[950, 10], [4, 36]], "test_model", cm_file)
    assert cm_file.exists()
    assert cm_file.stat().st_size > 1000

    mlruns_dir = tmp_path / "mlruns"
    run_id = log_detector_run(
        model_name="test_detector",
        params={"contamination": 0.02, "seed": 42},
        metrics={
            "precision": 0.80,
            "recall": 0.90,
            "f1": 0.85,
            "pr_auc": 0.92,
            "roc_auc": 0.99,
            "n_test": 1000,
            "n_true_anomalies": 40,
            "n_predicted_anomalies": 45,
            "confusion_matrix": [[951, 9], [4, 36]],
            "per_type_recall": {
                "outage": 1.0,
                "congestion": 0.9,
                "interference": 0.85,
                "handover_failure": 0.85,
            },
        },
        fit_time_sec=0.42,
        dataset_source="unit_test",
        tracking_dir=mlruns_dir,
        experiment_name="radio-unit-test",
    )
    assert run_id is not None
    pngs = list(mlruns_dir.rglob("*.png"))
    assert len(pngs) == 1
