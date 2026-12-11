# Telecom RAN & Business AI Platform

An end-to-end decision intelligence platform unifying **4G/5G Radio Access Network (RAN) KPI anomaly detection** with **enterprise business analytics**, SQL warehousing, MLflow experiment tracking, FastAPI real-time ingestion/scoring, security hardening, a custom **React + TypeScript + Tailwind CSS** operations UI, and a unified natural-language AI Co-Pilot.

Everything runs **100% offline** with zero paid API keys required (optional Gemini or AWS Bedrock enrichment automatically activates when credentials are configured, with deterministic KPI-grounded template fallback).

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
        API["FastAPI Unified Server (app/radio/api.py + app/web_api.py)"]
        ETL["Enterprise ETL Pipeline (app/etl/pipeline.py)"]
    end

    subgraph Warehouse["Storage & ML"]
        DB[("SQLite / PostgreSQL (cell_kpis, radio_alerts, operations_data)")]
        ML["4 Unsupervised Detectors + CPU Benchmark + MLflow"]
        EXP["Grounded Root-Cause Explainer + Webhook Guard"]
    end

    subgraph UI["Custom Operations Web UI (React + TypeScript + Recharts)"]
        HUB["Workspace Hub (/)"]
        RAN["Radio Suite: Telemetry · Hotspot Forensics · Triage · ROP Stream · ML & Hardware"]
        BIZ["Enterprise Suite: AI Co-Pilot · Executive BI · Prophet Forecast"]
    end

    S1 & S2 --> F --> API
    API --> ML --> EXP --> DB
    S3 --> ETL --> DB
    DB --> API --> HUB & RAN & BIZ
```

---

## Quick Start: From Setup to Live UI

### Option 1 — Local Python + React Web UI (Recommended)

```bash
# 1. Create a Python 3.11 virtual environment and install backend dependencies
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Generate 50-cell 14-day RAN KPIs, benchmark 4 detectors, and populate SQLite
.venv/bin/python -m app.radio.evaluate --no-mlflow

# 3. Run CPU-only hardware benchmarks (latency, model size, peak inference memory)
.venv/bin/python -m app.radio.benchmark_hw

# 4. Build the custom React + TypeScript frontend bundle
npm --prefix frontend install
npm --prefix frontend run build

# 5. Start the unified FastAPI + React Web UI server (port 8000)
.venv/bin/python -m uvicorn app.radio.api:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** for the live platform UI and **http://127.0.0.1:8000/docs** for interactive FastAPI Swagger docs.

*(For frontend hot-reload during development, run `npm --prefix frontend run dev` on `http://127.0.0.1:5173` while FastAPI runs on port `8000`.)*

### Option 2 — Docker Compose

```bash
docker compose up --build
```

---

## Platform Walkthrough & Screenshots

Every screen in the custom React UI is **data-first with zero prose clutter**: explanatory text, RF counter definitions (such as `PRB Utilization (%)`, `SINR`, `Drop Call Rate`), `NEXT CHECK` field rationale, ML metric formulas, and dataset methodology notes are tucked cleanly inside clickable **`(i)` info popovers** across every tab, KPI card, chart header, and triage card.

---

### Start Page — Workspace Hub (`http://127.0.0.1:8000/`)

Lands on a dark NOC-grade launcher with a persistent left navigation rail, live global KPI strip (Monitored Cells, Active RAN Alerts, Production Detector F1/PR-AUC, Enterprise Revenue), and four workspace cards displaying live metrics pulled straight from SQLite/PostgreSQL. Click any `(i)` icon to inspect a workspace or KPI definition without cluttering the dashboard.

![Workspace Hub](docs/ui_workspace_hub.png)

---

### Screen `01 · Cell Telemetry` (`/?tab=telemetry`)

Real-time 4G/5G radio telemetry inspector:
- **Top KPI Strip**: Monitored Radio Cells (`50` cells / `67,200` 15-min ROP intervals), Active Alerts Logged (`139 Critical · 325 High`), Production Detector (`lof_novelty`, `F1 0.875`, `PR-AUC 0.973`), and Alert Explainer Mode (`Template`, offline KPI rules with optional LLM).
- **Sector KPI Time-Series Inspector**: Interactive cell picker (`CELL_001`–`CELL_050`), primary KPI selector with dynamic `(i)` definition, `4D Test` / `14D Full` toggle, and color-coded anomaly markers (`Outage`, `Congestion`, `Interference`, `Handover Failure`) with rich hover tooltips.
- **Correlated Sector KPI Signatures**: Four synchronized traces (`PRB Utilization %`, `DL Throughput Mbps`, `Drop Call Rate %`, `Handover Success %`) with clickable `(i)` definitions and red anomaly pins.
- **Network Alert Density Matrix (Cell × Hour UTC)**: Click any cell ID to jump the inspector, or **click any numbered tile** (e.g., `CELL_001` at hour `19`, Red `6`) to launch a dedicated **Hotspot Forensics** tab.

![Cell Telemetry and Alert Density Matrix](docs/ui_cell_telemetry.png)

---

### New-Tab Drill-Down — Hotspot Forensics (`/?view=hotspot&cell=CELL_001&hour=19`)

Clicking any numbered tile in the Alert Density Matrix opens a full forensic breakdown in a new browser tab explaining **exactly why that cell × hour slot is colored red, amber, or blue**:
- **Color-Tier Trigger Banner**: Shows the exact density ratio (`6 / 8` network peak = `75.0%` → triggers the **Red Hotspot ≥ 75%** tier) against the 4-tier threshold scale (`Low <25%`, `Moderate 25–49%`, `Elevated 50–74%`, `Red ≥75%`).
- **Forensic KPI Strip**: Alerts in slot, dominant root cause, peak/average anomaly score, and network peak share.
- **RF Counter Deviation Table**: Compares observed averages across all 7 KPIs during the flagged ROPs against that cell's normal baseline for the exact same UTC hour (`Flagged Slot Avg`, `Normal Baseline`, `Delta`, `Deviation %`), with clickable `(i)` explanations on every KPI row.
- **All Flagged 15-Min ROP Incidents**: Lists every contributing interval with its full 7-KPI raw counter snapshot (`SINR`, `PRB Util`, `DL Thr`, `Drop Rate`, `HO Succ`, `Traffic`, `Active UEs`), top-3 z-score chips, plain-English diagnosis, and clickable `(i)` explanation on `NEXT CHECK`.

![Hotspot Forensics Drill-Down](docs/ui_hotspot_forensics.png)

---

### Screen `02 · Alert Triage` (`/?tab=triage`)

Operator incident queue designed for rapid NOC root-cause triage:
- **4 Fault-Class Counters**: `Cell Outages`, `Traffic Congestion`, `RF Interference`, and `Handover Failures`, each with a clickable `(i)` describing its RF KPI signature and remediation steps.
- **Fault Distribution Chart**: Grouped bar chart breaking down `Critical` vs. `High` severity across each classified root cause.
- **Filterable Triage Queue**: Filter by cell, fault class, sort order (`Newest First` or `Highest Score`), and row count. Every card displays top-3 z-score KPI chips, grounded plain-English explanation, and `NEXT CHECK` — each with inline `(i)` popovers explaining the exact telecom counters and field actions.

![Incident Triage and Root-Cause Queue](docs/ui_alert_triage.png)

---

### Screen `03 · Live ROP Stream` (`/?tab=stream`)

Live ingestion console wired directly into `POST /ingest/rop`:
- **1. Emit Live 15-Min ROP Batch**: Choose any cell, inject a scenario (`Nominal`, `RF Interference`, `Traffic Congestion`, `Cell Outage`, `Mobility Fault`), select `All 50 Cells` or `Single Cell`, optionally provide an SSRF-protected HTTPS webhook URL, and emit a real-time batch for instant ML scoring, SQL persistence, and triage card generation.
- **2. Public 4G LTE & CSV Connector**: Download the canonical 7-KPI CSV template, stream 1 real commercial ROP interval from the public 33-cell 4G LTE dataset in one click, or upload any custom operator CSV (auto-detects canonical 7-KPI, public 33-cell 4G LTE OSS, and 15-min lettered ROP tables).

For continuous automated streaming outside the browser, run the pluggable CLI feeder:
```bash
# Stream simulated 15-min ROP batches every 5 seconds into POST /ingest/rop
.venv/bin/python -m app.radio.feeder --mode simulated --interval 5 --batches 5

# Watch an inbox folder for dropped PM CSV exports (3GPP OSS file-drop pattern)
.venv/bin/python -m app.radio.feeder --mode watch --watch-dir data/rop_inbox

# Replay any historical CSV one 15-min interval at a time
.venv/bin/python -m app.radio.feeder --mode replay --csv path/to/your_ran_kpis.csv
```

![Live 15-Minute ROP Stream and Connectors](docs/ui_live_rop_stream.png)

---

### Screen `04 · ML & Hardware` (`/?tab=benchmarks`)

Complete model validation, real operator data honesty check, CPU-only hardware telemetry, and security posture — all structured as clean KPI cards, sortable tables, and side-by-side charts with methodology notes tucked inside `(i)` popovers:
1. **Primary Detector Benchmark (50 Cells, 2.0% Faults)**: Chronological Days 1–10 train / Days 11–14 test table across all 4 detectors + grouped Recall by Fault Class chart.
2. **Public Operator Validation (33 Commercial 4G LTE Cells)**: Transparent evaluation on 36,904 real commercial rows showing `N/A (no fault types)` for binary-only labels and linking the public dataset source inside `(i)`.
3. **CPU-Only Hardware Benchmark**: 4 KPI cards (`Apple M3` CPU-only, `lof_novelty` 1K-cell ROP latency `19.09 ms`, serialized bundle `5.05 MB`, peak inference memory `1.28 MB`), full measured 8-column table, and side-by-side Latency & Size/Memory charts.
4. **Security Controls Scorecard**: Live status cards for API Authentication, SSRF Webhook Guard, Injection & XSS Defense, and DoS/HTTP Header Hardening.

![ML Benchmark, Public LTE, CPU Hardware and Security](docs/ui_ml_hardware_benchmark.png)

---

### Unified AI Co-Pilot (`/?tab=copilot`)

Conversational SQL intelligence spanning **both** the 4G/5G Radio Network tables (`cell_kpis`, `radio_alerts`, benchmark reports) and the Enterprise Business warehouse (`operations_data`, `kpi_results`, `anomaly_logs`) with zero fabricated values. Includes clickable prompt chips, structured Markdown table responses, and follow-up suggestions.

![Unified AI Co-Pilot](docs/ui_ai_copilot.png)

---

### Executive Operational Intelligence (`/?tab=executive`)

Corporate BI workspace displaying live KPI cards (`Total Revenue`, `Gross Margin`, `Operating Margin`, `Business Health`, `Ops Efficiency` — each with `(i)` benchmark definitions), a monthly Revenue vs. Operational Costs composed chart, Regional Operating Margin horizontal bars, and a Department × Region Productivity Index matrix.

![Executive Operational Intelligence](docs/ui_executive_bi.png)

---

### Prophet Forecasting & Incident Logs (`/?tab=forecast`)

Predictive analytics and control view combining 90 days of trailing operational history with a 30-day multi-metric forecast (`Total Revenue`, `Total Costs`, `Efficiency Score`) and 95% confidence band, a live Isolation Forest Enterprise Incident Log table, and one-click Executive Report (`.md`) download.

![Prophet Forecasting and Incident Logs](docs/ui_forecast_control.png)

---

## Real Benchmark Results

> **Data Transparency Note**: The primary benchmark below is evaluated on **simulated 15-minute radio cell KPI data** (`50` cells × `14` days = `67,200` rows, `seed=42`) with physically coupled diurnal/weekly patterns and **injected labelled anomalies (~2.0%)** across four fault classes. All scalers, cell-hour baselines, and thresholds are fitted strictly on Days 1–10 (`48,000` rows) and evaluated chronologically on Days 11–14 (`19,200` rows, `384` true anomalies) with zero test leakage. To evaluate on your own dataset, run `.venv/bin/python -m app.radio.evaluate --csv path/to/file.csv`.

### Detector Comparison (`reports/radio_eval.md`)

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | Fit (s) |
|---|---:|---:|---:|---:|---:|---:|
| `lof_novelty` | 0.7996 | 0.9661 | 0.8750 | 0.9727 | 0.9994 | 0.38 |
| `rolling_zscore` | 0.7134 | 0.9010 | 0.7963 | 0.8273 | 0.9966 | 0.00 |
| `isolation_forest` | 0.7115 | 0.7708 | 0.7400 | 0.8577 | 0.9969 | 0.85 |
| `mlp_autoencoder` | 0.4592 | 0.7318 | 0.5643 | 0.6820 | 0.9916 | 1.22 |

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

## REST API Reference (`app/radio/api.py` + `app/web_api.py`)

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Service liveness check, loaded detector model, and database counts |
| `POST` | `/score` | Score a batch of cell KPI rows; returns anomaly score, flag, top-3 contributing KPIs, likely cause, and explanation |
| `POST` | `/ingest/rop` | Ingest a 15-min ROP batch: score, persist KPIs + alerts to SQLite/PostgreSQL, and optionally dispatch HTTPS alert webhooks |
| `GET` | `/cells/{cell_id}/alerts` | Retrieve recent diagnosed alerts for a specific cell (`?limit=20`) |
| `GET` | `/alerts/recent` | Retrieve the newest alerts across the entire monitored radio fleet (`?limit=25`) |
| `GET` | `/api/overview` | Live cross-workspace KPIs powering the React Workspace Hub |
| `GET` | `/api/radio/telemetry/{cell_id}` | 15-min KPI traces and aligned anomaly markers (`?window=4d\|14d`) |
| `GET` | `/api/radio/heatmap` | Cell × Hour UTC alert concentration matrix |
| `GET` | `/api/radio/hotspot/{cell_id}/{hour}` | Complete forensic drill-down for a clicked heatmap cell × hour slot |
| `GET` | `/api/radio/alerts` | Filterable triage queue plus fault-class & severity distributions |
| `GET` | `/api/radio/benchmarks` | Combined primary ML eval, public 4G LTE eval, CPU hardware benchmark, and security scorecard |
| `POST` | `/api/radio/emit-rop` · `/api/radio/stream-public-lte` · `/api/radio/upload-csv` | Live UI ingestion connectors forwarding into `/ingest/rop` |
| `POST` | `/api/copilot/ask` | Unified RAN + Enterprise SQL AI Co-Pilot endpoint |
| `GET` | `/api/business/executive` · `/api/business/forecast` | Executive BI metrics, productivity heatmap, Prophet forecasts, and incident logs |

---

## Security Controls (`app/radio/security.py`)

- **API Authentication**: Set `RADIO_API_KEY` in the environment to enforce constant-time `X-API-Key` verification (`401 Unauthorized` on missing/invalid keys); stays open for local offline demos when unset.
- **SSRF Protection on Alert Webhooks**: Outbound `webhook_url` enforces `https://`, blocks `localhost`, RFC1918 private networks (`10.x`, `172.16.x`, `192.168.x`, `127.x`), and cloud metadata IPs (`169.254.169.254`), validates DNS resolution, and supports an explicit `ALLOWED_WEBHOOK_HOSTS` allowlist.
- **XSS, SQLi & Prompt Injection Defense**: React auto-escapes rendered fields, `cell_id` is strictly validated against `^[A-Za-z0-9_.\-]{1,64}$`, and all database access uses SQLAlchemy parameterized ORM queries (zero raw SQL).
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
│   │                      # FastAPI service, feeder, grounded explainer, security controls
│   ├── reporting/         # Executive Markdown report exporter
│   └── web_api.py         # Unified REST API router powering the React frontend
├── frontend/              # Custom React 18 + TypeScript + Tailwind CSS + Recharts Web UI
│   └── src/
│       ├── components/    # Portal-positioned clickable (i) InfoPopover, KpiCard, SectionHeader
│       ├── lib/           # Typed API client & centralized telecom/ML/BI glossary
│       └── pages/         # Hub, Telemetry, Hotspot Forensics, Triage, Stream, Benchmarks,
│                          # AI Co-Pilot, Executive BI, Forecast & Control
├── docs/                  # Live Chrome screenshots embedded in README
├── reports/               # Generated benchmark reports (radio_eval.md, radio_eval_public_lte.md, radio_hw_benchmark.md)
├── tests/                 # 23 pytest unit, leakage, API, feeder, dataset, hardware benchmark, Co-Pilot & security tests
├── .github/workflows/     # GitHub Actions CI (ruff + pytest on push / PR)
├── Dockerfile             # Production container image
└── docker-compose.yml     # Full-stack orchestration (PostgreSQL + FastAPI)
```

---

## Testing & Continuous Integration

Run linting, frontend type-checking/build, and the full Python test suite locally:

```bash
.venv/bin/ruff check app/radio app/web_api.py tests pages/5_Radio_Network_Monitor.py pages/6_Radio_Alert_Triage.py pages/7_Radio_Live_Ingestion.py pages/8_Radio_Model_Benchmark.py
.venv/bin/python -m pytest -q
npm --prefix frontend run build
```

GitHub Actions (`.github/workflows/ci.yml`) automatically runs `ruff` and `pytest -q` on every push and pull request to `main`.
