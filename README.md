# Telecom RAN & Business AI Platform

An end-to-end decision intelligence platform unifying **4G/5G Radio Access Network (RAN) KPI anomaly detection** with **enterprise business analytics**, SQL warehousing, MLflow experiment tracking, FastAPI real-time ingestion/scoring, security hardening, and a unified natural-language AI Co-Pilot.

Everything runs **100% offline** with zero paid API keys required (optional Gemini or AWS Bedrock enrichment automatically activates when credentials are configured, with deterministic grounded template fallback).

---

## Architecture Overview

```mermaid
flowchart LR
    subgraph Sources["Data Sources"]
        S1["Simulated 50-Cell 15-min ROP Stream"]
        S2["Public 4G LTE 33-Cell / Lettered ROP CSVs"]
        S3["Enterprise Operational CSV Extracts"]
    end

    subgraph Ingestion["ETL & Streaming API"]
        F["Pluggable ROP Feeder (app/radio/feeder.py)"]
        API["FastAPI Service (POST /ingest/rop, /score)"]
        ETL["Enterprise ETL Pipeline (app/etl/pipeline.py)"]
    end

    subgraph Warehouse["Storage & ML"]
        DB[("SQLite / PostgreSQL (cell_kpis, radio_alerts, operations_data)")]
        ML["4 Unsupervised Detectors + MLflow Tracking"]
        EXP["Grounded Root-Cause Explainer + Webhook Guard"]
    end

    subgraph UI["Minimalist Workspace Hub & Suites (Streamlit)"]
        HUB["Start Page: 4-Card Workspace Hub (main.py)"]
        RAN["Radio Suite: 01 Telemetry · 02 Triage · 03 Stream · 04 ML & Security"]
        BIZ["Business Suite: Executive · Forecast & ML · Control Center"]
        AI["Unified AI Co-Pilot (Business + RAN SQL Q&A)"]
    end

    S1 & S2 --> F --> API
    API --> ML --> EXP --> DB
    S3 --> ETL --> DB
    DB --> HUB
    HUB --> RAN & BIZ & AI
```

---

## Quick Start: From Setup to Start Page

### Option 1 — Local Python (Recommended for Development)

```bash
# 1. Create a Python 3.11 virtual environment and install dependencies
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Generate 50-cell 14-day RAN KPIs, benchmark 4 detectors, log MLflow runs, and populate SQLite
.venv/bin/python -m app.radio.evaluate

# 3. Start the FastAPI scoring & 15-min ROP ingestion service (port 8000)
.venv/bin/uvicorn app.radio.api:app --host 127.0.0.1 --port 8000

# 4. In a second terminal, launch the Streamlit Workspace Hub (port 8501)
.venv/bin/streamlit run main.py

# 5. (Optional) Launch MLflow UI to inspect runs, parameters, and confusion matrices (port 5050)
.venv/bin/mlflow ui --backend-store-uri file:./mlruns --port 5050
```

### Option 2 — Docker Compose (Full Stack: PostgreSQL + Streamlit + FastAPI)

```bash
docker compose up --build
```

- **Start Page (Workspace Hub)**: `http://127.0.0.1:8501`
- **FastAPI Swagger Docs**: `http://127.0.0.1:8000/docs`
- **MLflow Experiment UI**: `http://127.0.0.1:5050`

---

## Walkthrough: How to Enter & Navigate Every Screen

### Start Page — Workspace Hub (`http://127.0.0.1:8501`)

When you open `http://127.0.0.1:8501`, you land on the **Workspace Hub** (`main.py`). It displays live summary metrics pulled directly from the SQL database across four dedicated workspaces—select the domain you want without clutter:

![Workspace Hub Start Page](docs/hub_workspace.png)

Every workspace includes a `← Hub` button in its single-row navigation bar so you can return to this launcher in one click.

---

### Workspace 01 — Radio Network Intelligence (4 Focused Screens)

Click **Open Radio Network Suite** from the Hub to enter the four single-purpose NOC screens. Switch cleanly between them via the top bar (`← Hub` | `01 · Cell Telemetry` | `02 · Alert Triage` | `03 · Live ROP Stream` | `04 · ML & Security`).

#### Screen `01 · Cell Telemetry` (`pages/5_Radio_Network_Monitor.py`)
- **What it shows**: Top telemetry strip (Monitored Cells, Active Alerts, Best Detector F1/PR-AUC, Alert Explainer Mode), interactive cell selector (`CELL_001`–`CELL_050`), primary KPI time-series chart with color-coded fault diamonds (`outage`, `congestion`, `interference`, `handover_failure`), four correlated sector KPI traces (`PRB Utilization`, `DL Throughput`, `Drop Call Rate`, `Handover Success`), and a network-wide **Cell × Hour Alert Density Matrix**.
- **How to use it**: Pick any cell and KPI trace to inspect how signal drops, PRB saturation, and throughput degradation align during fault windows; switch between the 4-day unseen test split and the full 14-day window.

![Screen 01 Cell Telemetry](docs/radio_cell_telemetry.png)

#### Screen `02 · Alert Triage` (`pages/6_Radio_Alert_Triage.py`)
- **What it shows**: Fault-class breakdown counters (`Cell Outages`, `Traffic Congestion`, `RF Interference`, `Handover Failures`), severity distribution chart (`Critical` vs. `High`), cell/fault/sort filters, and grounded plain-English operator triage cards.
- **How to use it**: Filter by cell or fault class, sort by newest or highest anomaly score, inspect the exact top-3 KPI z-score deviations on each card, and follow the **NEXT CHECK** operational verification step.

![Screen 02 Alert Triage](docs/radio_alert_triage.png)

#### Screen `03 · Live ROP Stream` (`pages/7_Radio_Live_Ingestion.py`)
- **What it shows**: Two live ingestion connectors wired directly to `POST /ingest/rop`:
  1. **Emit Live 15-Min ROP Batch** — Select any cell, pick a scenario (`Nominal`, `RF Interference`, `Traffic Congestion`, `Cell Outage`, `Mobility Fault`), choose full 50-cell network batch or single cell, optionally supply an HTTPS webhook URL, and emit a live batch to see sub-second scoring, DB persistence, and instant triage cards.
  2. **Stream Custom or Public 4G LTE CSV** — Download the exact 7-KPI CSV template, click **Stream 1 ROP · Public 4G LTE Data** to score real commercial 33-cell LTE counters, or upload any custom CSV (canonical 7-KPI, public 33-cell 4G LTE OSS, or 15-min lettered ROP format—auto-detected automatically).

For continuous automated streaming outside the browser, run the pluggable CLI feeder:
```bash
# Stream simulated 15-min ROP batches every 5 seconds into POST /ingest/rop
.venv/bin/python -m app.radio.feeder --mode simulated --interval 5 --batches 5

# Watch an inbox folder for dropped PM CSV exports (3GPP OSS file-drop pattern)
.venv/bin/python -m app.radio.feeder --mode watch --watch-dir data/rop_inbox

# Replay any historical CSV one 15-min interval at a time
.venv/bin/python -m app.radio.feeder --mode replay --csv path/to/your_ran_kpis.csv
```

#### Screen `04 · ML & Security` (`pages/8_Radio_Model_Benchmark.py`)
- **What it shows**: Side-by-side comparison of all four unsupervised anomaly detectors on the chronological 4-day unseen test split, per-fault-class recall bar chart, honest validation results on the real public 33-cell 4G LTE OSS dataset, CPU-only inference latency/size/memory hardware benchmarks, and the active security controls scorecard.

![Screen 04 ML Benchmark and Security](docs/radio_benchmark_security.png)

---

### Workspace 02 — Unified AI Co-Pilot (`pages/4_AI_Co_Pilot.py`)

Click **Open AI Co-Pilot** from the Hub to query **both** the 4G/5G Radio Network tables and the Enterprise Business warehouse in plain English—with zero fabricated numbers:
- **Radio Network prompts**: `"Give me a radio network status overview"`, `"Tell me about CELL_027"`, `"Explain recent radio interference alerts"`, `"Compare radio anomaly detector models"`
- **Enterprise Business prompts**: `"What is driving our highest operational costs?"`, `"Which region has the best operating margin?"`, `"Give me an executive health overview"`

---

### Workspace 03 — Executive Business Analytics (`pages/1_Executive_Summary.py`)

Click **Open Executive Dashboard** from the Hub to view corporate revenue, gross and operating margins, business health score, regional breakdowns (APAC, EMEA, LATAM, North America), and department efficiency metrics synced from `operations_data` and `kpi_results`.

---

### Workspace 04 — Forecasting & Operations Control (`pages/2_Forecasting_&_Anomalies.py`, `pages/3_Data_Management.py`)

- **Forecast & ML** (`pages/2_Forecasting_&_Anomalies.py`): 30-day Prophet forecasts with 95% confidence bands across Revenue, Costs, and Efficiency, plus Isolation Forest operational incident logs.
- **Control Center** (`pages/3_Data_Management.py`): Upload new enterprise CSV extracts, run the end-to-end ETL + KPI + Anomaly + Prophet analytics suite, and export a Markdown Executive Summary report.

---

## Real Benchmark Results

> **Data Transparency Note**: The primary benchmark below is evaluated on **simulated 15-minute radio cell KPI data** (`50` cells × `14` days = `67,200` rows, `seed=42`) with physically coupled diurnal/weekly patterns and **injected labelled anomalies (~2.0%)** across four fault classes. All scalers, cell-hour baselines, and thresholds are fitted strictly on Days 1–10 (`48,000` rows) and evaluated chronologically on Days 11–14 (`19,200` rows, `384` true anomalies) with zero test leakage. To evaluate on your own dataset, run `python -m app.radio.evaluate --csv path/to/file.csv`.

### Detector Comparison (`reports/radio_eval.md`)

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | Fit (s) |
|---|---:|---:|---:|---:|---:|---:|
| `lof_novelty` | 0.7996 | 0.9661 | 0.8750 | 0.9727 | 0.9994 | 0.36 |
| `rolling_zscore` | 0.7134 | 0.9010 | 0.7963 | 0.8273 | 0.9966 | 0.00 |
| `isolation_forest` | 0.7115 | 0.7708 | 0.7400 | 0.8577 | 0.9969 | 0.88 |
| `mlp_autoencoder` | 0.4592 | 0.7318 | 0.5643 | 0.6820 | 0.9916 | 1.55 |

### Recall per Anomaly Type (Test Split)

| Model | outage | congestion | interference | handover_failure |
|---|---:|---:|---:|---:|
| `lof_novelty` | 1.0000 | 0.8817 | 0.9792 | 1.0000 |
| `rolling_zscore` | 1.0000 | 0.6774 | 0.9167 | 1.0000 |
| `isolation_forest` | 1.0000 | 1.0000 | 0.7708 | 0.2826 |
| `mlp_autoencoder` | 1.0000 | 0.8817 | 0.0417 | 1.0000 |

### Alert Explanation Mode

- **Explainer Mode**: Offline `template` fallback (deterministic KPI-grounded rules; live Gemini / AWS Bedrock enrichment activates automatically when `GEMINI_API_KEY` or AWS credentials are set).
- **Cause-Match Evaluation**: Not reported in offline `template` mode because the template fallback uses deterministic KPI threshold rules that mirror the simulated fault definitions (reporting a match percentage in template mode would be circular). Set `GEMINI_API_KEY` or AWS Bedrock credentials and run `.venv/bin/python -m app.radio.evaluate --use-llm` to measure genuine LLM cause-match accuracy.

### CPU-Only Inference Latency, Model Size & Peak Memory (`reports/radio_hw_benchmark.md`)

Measured strictly on **CPU-only (no GPU)** via `.venv/bin/python -m app.radio.benchmark_hw` (`Apple M3`, 8 logical cores, macOS arm64, Python `3.11.16`, scikit-learn `1.4.1.post1`; 5 warmup + 30 timed `detector.predict(X)` runs on 48,000-row fitted models, uncompressed `joblib.dump` size, `tracemalloc` peak inference memory; shared `RadioFeaturePipeline` size: `0.2189 MB`):

| Model | 50-Cell ROP p50 (ms) | 50-Cell ROP p95 (ms) | 1,000-Cell ROP p50 (ms) | 1,000-Cell ROP p95 (ms) | Model Size (MB) | Peak Mem 50-Cell (MB) | Peak Mem 1,000-Cell (MB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rolling_zscore` | 0.008 | 0.010 | 0.042 | 0.042 | 0.0002 | 0.0260 | 0.3922 |
| `mlp_autoencoder` | 0.069 | 0.075 | 0.405 | 1.575 | 0.0360 | 0.0310 | 0.5517 |
| `isolation_forest` | 1.778 | 1.815 | 8.386 | 9.060 | 2.4089 | 0.0274 | 0.3029 |
| `lof_novelty` | 1.595 | 1.839 | 19.086 | 20.349 | 4.8351 | 0.1396 | 1.2823 |

### Public Operator Dataset Validation (`reports/radio_eval_public_lte.md`)

`app/radio/public_datasets.py` automatically detects and maps three schemas:
- **Public 33-Cell 4G LTE OSS Dataset** (`Time;CellName;PRBUsageUL;PRBUsageDL;meanThr_DL;...;Unusual`, `36,904` commercial cell rows) — Source: [NetworkPerformanceAnalysis `data/train.csv`](https://github.com/mahmoudalbardan/NetworkPerformanceAnalysis/blob/main/data/train.csv)
- **15-Minute Lettered ROP KPI Tables** (`Timestamp`, `A..J` + anomaly label columns)
- **Canonical 7-KPI CSVs**

> **Honest Real-Data Finding**: On the public 33-cell 4G LTE OSS dataset (`25,308` train / `11,596` test rows), the operator's `Unusual` label is binary-only (no fault-type subclasses; per-fault-type recall is reported as `N/A (no fault types in this dataset)`) and occurs in **27.5%** of all intervals (frequent operational regime shifts rather than rare ~2% tail faults). Purely unsupervised outlier detectors therefore achieve PR-AUC `0.271–0.287` (vs. `0.973` on rare 2% faults), demonstrating why high-prevalence operational labels require supervised classification in production while unsupervised detectors excel at rare tail faults.

---

## REST API Reference (`app/radio/api.py`)

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Service liveness check, loaded detector model, and database counts |
| `POST` | `/score` | Score a batch of cell KPI rows; returns anomaly score, flag, top-3 contributing KPIs, likely cause, and explanation |
| `POST` | `/ingest/rop` | Ingest a 15-min ROP batch: score, persist KPIs + alerts to SQLite/PostgreSQL, and optionally dispatch HTTPS alert webhooks |
| `GET` | `/cells/{cell_id}/alerts` | Retrieve recent diagnosed alerts for a specific cell (`?limit=20`) |
| `GET` | `/alerts/recent` | Retrieve the newest alerts across the entire monitored radio fleet (`?limit=25`) |

---

## Security Controls (`app/radio/security.py`)

- **API Authentication**: Set `RADIO_API_KEY` in the environment to enforce constant-time `X-API-Key` verification (`401 Unauthorized` on missing/invalid keys); stays open for local offline demos when unset.
- **SSRF Protection on Alert Webhooks**: Outbound `webhook_url` enforces `https://`, blocks `localhost`, RFC1918 private networks (`10.x`, `172.16.x`, `192.168.x`, `127.x`), and cloud metadata IPs (`169.254.169.254`), validates DNS resolution, and supports an explicit `ALLOWED_WEBHOOK_HOSTS` allowlist.
- **XSS, SQLi & Prompt Injection Defense**: All dynamic UI alert fields are HTML-escaped; `cell_id` is strictly validated against `^[A-Za-z0-9_.\-]{1,64}$`; all database access uses SQLAlchemy parameterized ORM queries (zero raw SQL).
- **DoS & HTTP Header Hardening**: Batch ingestion capped at `5,000` rows, CSV uploads capped at `25 MB`, plus `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`.

---

## Project Structure

```text
telecom-ran-ai-platform/
├── app/
│   ├── ai_insights/       # Unified AI Co-Pilot (Business + Radio SQL reasoning)
│   ├── analytics/         # Enterprise KPI & Isolation Forest engines
│   ├── database/          # SQLAlchemy models (OperationalData, CellKPI, RadioAlert) & session
│   ├── etl/               # Enterprise CSV ETL pipeline
│   ├── forecasting/       # Prophet multi-metric forecasting engine
│   ├── radio/             # RAN simulator, public dataset adapters, leak-free features,
│   │                      # 4 ML detectors, CPU hardware benchmark, MLflow tracking,
│   │                      # FastAPI, feeder, explainer, security
│   ├── reporting/         # Executive Markdown report exporter
│   └── utils/             # Shared styles & minimalist top navigation
├── docs/                  # Platform screenshots embedded in README
├── pages/
│   ├── 1_Executive_Summary.py
│   ├── 2_Forecasting_&_Anomalies.py
│   ├── 3_Data_Management.py
│   ├── 4_AI_Co_Pilot.py
│   ├── 5_Radio_Network_Monitor.py    # Radio Screen 01: Cell Telemetry & Heatmap
│   ├── 6_Radio_Alert_Triage.py       # Radio Screen 02: Plain-English Incident Triage
│   ├── 7_Radio_Live_Ingestion.py     # Radio Screen 03: Live ROP Stream & CSV Connector
│   └── 8_Radio_Model_Benchmark.py    # Radio Screen 04: ML Benchmark & Security Posture
├── reports/               # Generated benchmark reports (radio_eval.md, radio_eval_public_lte.md, radio_hw_benchmark.md)
├── tests/                 # 23 pytest unit, leakage, API, feeder, dataset, hardware benchmark, Co-Pilot & security tests
├── .github/workflows/     # GitHub Actions CI (ruff + pytest on push / PR)
├── main.py                # Start Page: Minimalist 4-Card Workspace Hub
├── Dockerfile             # Production container image
└── docker-compose.yml     # Full-stack orchestration (PostgreSQL + Streamlit + FastAPI)
```

---

## Testing & Continuous Integration

Run linting and the full test suite locally:

```bash
.venv/bin/ruff check main.py app/radio tests pages/5_Radio_Network_Monitor.py pages/6_Radio_Alert_Triage.py pages/7_Radio_Live_Ingestion.py pages/8_Radio_Model_Benchmark.py
.venv/bin/pytest -q
```

GitHub Actions (`.github/workflows/ci.yml`) automatically runs `ruff` and `pytest -q` on every push and pull request to `main`.
