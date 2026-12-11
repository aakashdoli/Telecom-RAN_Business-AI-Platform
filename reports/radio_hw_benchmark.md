# Radio Anomaly Detectors — CPU-Only Hardware Benchmark

- **Generated (UTC)**: 2026-12-11 15:05:25 UTC
- **Device**: `CPU-only (no GPU)` (`Apple M3`, 8 logical cores, Darwin 27.2.0 (arm64))
- **Runtime**: Python `3.11.16` · scikit-learn `1.4.1.post1`
- **Training Set**: 48,000 rows (`64` engineered features)
- **Shared Feature Pipeline Size**: `0.2189 MB`
- **Measurement Protocol**: 5 warmup + 30 timed `detector.predict(X)` runs per batch; `joblib.dump` artifact size; `tracemalloc` peak inference memory.

## Detector Latency, Serialized Size & Peak Inference Memory (CPU-Only)

| Model | 50-Cell ROP p50 (ms) | 50-Cell ROP p95 (ms) | 1,000-Cell ROP p50 (ms) | 1,000-Cell ROP p95 (ms) | Model Size (MB) | Peak Mem 50-Cell (MB) | Peak Mem 1,000-Cell (MB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rolling_zscore` | 0.008 | 0.010 | 0.042 | 0.042 | 0.0002 | 0.0260 | 0.3922 |
| `mlp_autoencoder` | 0.069 | 0.075 | 0.405 | 1.575 | 0.0360 | 0.0310 | 0.5517 |
| `isolation_forest` | 1.778 | 1.815 | 8.386 | 9.060 | 2.4089 | 0.0274 | 0.3029 |
| `lof_novelty` | 1.595 | 1.839 | 19.086 | 20.349 | 4.8351 | 0.1396 | 1.2823 |
