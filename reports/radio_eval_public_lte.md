# Radio Network KPI Anomaly Detection — Evaluation Report

- **Generated (UTC)**: 2026-12-11 15:04:30 UTC
- **Dataset**: `csv:data/public_lte_4g_cells.csv` (simulated with injected labelled anomalies unless a `--csv` path was supplied)
- **Chronological Split**: 25,308 train rows (first 10 days) / 11,596 test rows (last 4 days; 3,183 true anomalies, 27.45%)
- **Selected Production Model**: `mlp_autoencoder` (highest test F1)

## Detector Comparison (Test Split)

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | Fit (s) |
|---|---:|---:|---:|---:|---:|---:|
| `mlp_autoencoder` | 0.2754 | 0.9450 | 0.4265 | 0.2710 | 0.4981 | 1.28 |
| `lof_novelty` | 0.2755 | 0.8448 | 0.4154 | 0.2866 | 0.5226 | 0.32 |
| `rolling_zscore` | 0.2844 | 0.5441 | 0.3736 | 0.2802 | 0.5181 | 0.00 |
| `isolation_forest` | 0.2806 | 0.3154 | 0.2970 | 0.2739 | 0.5049 | 0.53 |

## Recall per Anomaly Type (Test Split)

| Model | outage | congestion | interference | handover_failure |
|---|---:|---:|---:|---:|
| `mlp_autoencoder` | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) |
| `lof_novelty` | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) |
| `rolling_zscore` | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) |
| `isolation_forest` | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) | N/A (no fault types in this dataset) |

## Alert Explanation Mode

- **Explainer Mode**: `template`
- **Cause-Match Evaluation**: N/A (no fault types in this dataset; binary anomaly label only).
