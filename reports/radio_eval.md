# Radio Network KPI Anomaly Detection — Evaluation Report

- **Generated (UTC)**: 2026-12-11 12:38:30 UTC
- **Dataset**: `simulated(cells=50,days=14,seed=42)` (simulated with injected labelled anomalies unless a `--csv` path was supplied)
- **Chronological Split**: 48,000 train rows (first 10 days) / 19,200 test rows (last 4 days; 384 true anomalies, 2.00%)
- **Selected Production Model**: `lof_novelty` (highest test F1)

## Detector Comparison (Test Split)

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | Fit (s) |
|---|---:|---:|---:|---:|---:|---:|
| `lof_novelty` | 0.7996 | 0.9661 | 0.8750 | 0.9727 | 0.9994 | 0.36 |
| `rolling_zscore` | 0.7134 | 0.9010 | 0.7963 | 0.8273 | 0.9966 | 0.00 |
| `isolation_forest` | 0.7115 | 0.7708 | 0.7400 | 0.8577 | 0.9969 | 0.88 |
| `mlp_autoencoder` | 0.4592 | 0.7318 | 0.5643 | 0.6820 | 0.9916 | 1.55 |

## Recall per Anomaly Type (Test Split)

| Model | outage | congestion | interference | handover_failure |
|---|---:|---:|---:|---:|
| `lof_novelty` | 1.0000 | 0.8817 | 0.9792 | 1.0000 |
| `rolling_zscore` | 1.0000 | 0.6774 | 0.9167 | 1.0000 |
| `isolation_forest` | 1.0000 | 1.0000 | 0.7708 | 0.2826 |
| `mlp_autoencoder` | 1.0000 | 0.8817 | 0.0417 | 1.0000 |

## Alert Explanation Cause-Match Rate

- **Explainer Mode**: `template`
- **On True-Positive Test Alerts (lof_novelty)**: 371/371 (100.0%)
- **On All Injected Test Anomalies**: 384/384 (100.0%)

| Anomaly Type | Match Rate (True-Positive Alerts) | Match Rate (All Injected Test) |
|---|---:|---:|
| `outage` | 100.0% | 100.0% |
| `congestion` | 100.0% | 100.0% |
| `interference` | 100.0% | 100.0% |
| `handover_failure` | 100.0% | 100.0% |
