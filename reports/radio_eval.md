# Radio Network KPI Anomaly Detection — Evaluation Report

- **Generated (UTC)**: 2026-12-11 15:03:15 UTC
- **Dataset**: `simulated(cells=50,days=14,seed=42)` (simulated with injected labelled anomalies unless a `--csv` path was supplied)
- **Chronological Split**: 48,000 train rows (first 10 days) / 19,200 test rows (last 4 days; 384 true anomalies, 2.00%)
- **Selected Production Model**: `lof_novelty` (highest test F1)

## Detector Comparison (Test Split)

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | Fit (s) |
|---|---:|---:|---:|---:|---:|---:|
| `lof_novelty` | 0.7996 | 0.9661 | 0.8750 | 0.9727 | 0.9994 | 0.38 |
| `rolling_zscore` | 0.7134 | 0.9010 | 0.7963 | 0.8273 | 0.9966 | 0.00 |
| `isolation_forest` | 0.7115 | 0.7708 | 0.7400 | 0.8577 | 0.9969 | 0.85 |
| `mlp_autoencoder` | 0.4592 | 0.7318 | 0.5643 | 0.6820 | 0.9916 | 1.22 |

## Recall per Anomaly Type (Test Split)

| Model | outage | congestion | interference | handover_failure |
|---|---:|---:|---:|---:|
| `lof_novelty` | 1.0000 | 0.8817 | 0.9792 | 1.0000 |
| `rolling_zscore` | 1.0000 | 0.6774 | 0.9167 | 1.0000 |
| `isolation_forest` | 1.0000 | 1.0000 | 0.7708 | 0.2826 |
| `mlp_autoencoder` | 1.0000 | 0.8817 | 0.0417 | 1.0000 |

## Alert Explanation Mode

- **Explainer Mode**: `template`
- **Cause-Match Evaluation**: Not reported in offline `template` mode. The template fallback uses deterministic KPI threshold rules that mirror the simulated fault definitions, so reporting a match percentage in template mode would be circular. Set `GEMINI_API_KEY` (or AWS Bedrock credentials) and run `python -m app.radio.evaluate --use-llm` to measure genuine LLM cause-match accuracy.
