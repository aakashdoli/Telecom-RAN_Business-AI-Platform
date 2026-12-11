# Telecom RAN KPI Anomaly Detection & Business Analytics

- **Problem**: Detects and explains faults in 4G/5G radio cell KPIs (SINR, PRB load, throughput, drop rate, handover success) across 15-minute Result Output Period (ROP) intervals.
- **Best result**: `lof_novelty` reaches **F1 0.875** and **PR-AUC 0.973** (96.6% recall) across four unsupervised detectors evaluated on a strict chronological train/test split.
- **CPU speed & footprint**: Scores a 1,000-cell 15-minute batch in **19 ms** (median, CPU-only on Apple M3) with a **5.05 MB** model bundle and **1.28 MB** peak inference memory.
- **Data**: Primary benchmark uses simulated 50-cell KPIs with ~2% injected faults, paired with a validation run on real operator data from a public 33-cell 4G LTE dataset.
- **Stack**: FastAPI ingestion/scoring API, React + TypeScript web UI, SQLite/PostgreSQL storage, and local KPI-grounded alert explanations (optional Gemini or AWS Bedrock).

---

## Quick Start

```bash
# 1. Create a Python 3.11 environment and install backend dependencies
python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Generate 50-cell 14-day KPIs, benchmark all 4 detectors, and populate SQLite
.venv/bin/python -m app.radio.evaluate --no-mlflow

# 3. Measure CPU-only latency, serialized model size, and peak memory
.venv/bin/python -m app.radio.benchmark_hw

# 4. Build the React + TypeScript frontend
npm --prefix frontend install
npm --prefix frontend run build

# 5. Start the FastAPI server (serves both the API and the React UI on port 8000)
.venv/bin/python -m uvicorn app.radio.api:app --host 127.0.0.1 --port 8000
```

- **Web UI**: `http://127.0.0.1:8000`
- **Swagger API Docs**: `http://127.0.0.1:8000/docs`
- **Frontend dev mode (optional)**: `npm --prefix frontend run dev` on `http://127.0.0.1:5173`
- **Docker Compose**: `docker compose up --build`

---

## Radio Benchmark Results

> **Dataset note**: The primary benchmark below uses **simulated 15-minute radio cell KPIs** (`50` cells × `14` days = `67,200` rows, `seed=42`) with diurnal/weekly patterns and **~2.0% injected faults** across four classes (`outage`, `congestion`, `interference`, `handover_failure`). All scalers, cell-hour baselines, and thresholds are fitted strictly on Days 1–10 (`48,000` rows) and tested chronologically on Days 11–14 (`19,200` rows, `384` true faults) with no test leakage. To run on your own CSV, use `.venv/bin/python -m app.radio.evaluate --csv path/to/file.csv`.

### Detector Comparison (`reports/radio_eval.md`)

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | Fit (s) |
|---|---:|---:|---:|---:|---:|---:|
| `lof_novelty` | 0.7996 | 0.9661 | 0.8750 | 0.9727 | 0.9994 | 0.38 |
| `rolling_zscore` | 0.7134 | 0.9010 | 0.7963 | 0.8273 | 0.9966 | 0.00 |
| `isolation_forest` | 0.7115 | 0.7708 | 0.7400 | 0.8577 | 0.9969 | 0.85 |
| `mlp_autoencoder` | 0.4592 | 0.7318 | 0.5643 | 0.6820 | 0.9916 | 1.22 |

### Recall by Fault Class (Test Split)

| Model | outage | congestion | interference | handover_failure |
|---|---:|---:|---:|---:|
| `lof_novelty` | 1.0000 | 0.8817 | 0.9792 | 1.0000 |
| `rolling_zscore` | 1.0000 | 0.6774 | 0.9167 | 1.0000 |
| `isolation_forest` | 1.0000 | 1.0000 | 0.7708 | 0.2826 |
| `mlp_autoencoder` | 1.0000 | 0.8817 | 0.0417 | 1.0000 |

### Alert Explanations

- **Default mode (`template`)**: Deterministic KPI-grounded rules run locally with no API keys required. Gemini or AWS Bedrock activates automatically when credentials are configured.
- **Why no template match % is reported**: The rule-based fallback uses KPI thresholds that mirror the simulated fault definitions, so reporting a match rate in template mode would be circular. Set `GEMINI_API_KEY` or AWS Bedrock credentials and run `.venv/bin/python -m app.radio.evaluate --use-llm` to measure LLM cause-match accuracy.

### CPU-Only Inference Latency, Model Size & Peak Memory (`reports/radio_hw_benchmark.md`)

Measured on **CPU-only (no GPU)** via `.venv/bin/python -m app.radio.benchmark_hw` (`Apple M3`, 8 logical cores, macOS arm64, Python `3.11.16`, scikit-learn `1.4.1.post1`; 5 warmup + 30 timed `detector.predict(X)` runs on 48,000-row fitted models; uncompressed `joblib.dump` size; `tracemalloc` peak memory; shared `RadioFeaturePipeline` size: `0.2189 MB`):

| Model | 50-Cell ROP p50 (ms) | 50-Cell ROP p95 (ms) | 1,000-Cell ROP p50 (ms) | 1,000-Cell ROP p95 (ms) | Model Size (MB) | Peak Mem 50-Cell (MB) | Peak Mem 1,000-Cell (MB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `rolling_zscore` | 0.008 | 0.010 | 0.042 | 0.042 | 0.0002 | 0.0260 | 0.3922 |
| `mlp_autoencoder` | 0.069 | 0.075 | 0.405 | 1.575 | 0.0360 | 0.0310 | 0.5517 |
| `isolation_forest` | 1.778 | 1.815 | 8.386 | 9.060 | 2.4089 | 0.0274 | 0.3029 |
| `lof_novelty` | 1.595 | 1.839 | 19.086 | 20.349 | 4.8351 | 0.1396 | 1.2823 |

### Public 4G LTE Dataset Validation (`reports/radio_eval_public_lte.md`)

`app/radio/public_datasets.py` detects and maps three CSV schemas automatically:
- **Public 33-Cell 4G LTE Dataset** (`Time;CellName;PRBUsageUL;PRBUsageDL;meanThr_DL;...;Unusual`, `36,904` rows of real operator data from a public dataset) — Source: [NetworkPerformanceAnalysis `data/train.csv`](https://github.com/mahmoudalbardan/NetworkPerformanceAnalysis/blob/main/data/train.csv)
- **15-Minute Lettered ROP KPI Tables** (`Timestamp`, `A..J` + anomaly label columns)
- **Canonical 7-KPI CSVs**

> **Real-data finding**: On the public 33-cell 4G LTE dataset (`25,308` train / `11,596` test rows), the `Unusual` label is binary only (no fault subclasses; per-type recall is reported as `N/A (no fault types in this dataset)`) and appears in **27.5%** of all rows—frequent regime shifts rather than rare ~2% faults. Purely unsupervised outlier detectors therefore reach PR-AUC `0.271–0.287` (vs. `0.973` on rare 2% faults), showing why high-prevalence labels need supervised models while unsupervised detectors fit rare tail faults.

---

## Radio Web UI Walkthrough

The frontend is a React + TypeScript + Tailwind CSS app served directly by FastAPI. Screens show data only—definitions for radio KPIs (like `PRB Utilization (%)`, `SINR`, `Drop Call Rate`), `NEXT CHECK` items, ML metrics, and dataset notes open on click via **`(i)`** popovers so pages stay clean.

### Start Page — Workspace Hub (`/`)

Shows live database counts across the monitored cells, active alerts, production detector F1/PR-AUC, and links into each Radio view from the left sidebar or workspace cards.

![Workspace Hub](docs/ui_workspace_hub.png)

### 01 · Cell Telemetry (`/?tab=telemetry`)

- **Top KPI strip**: Monitored cells (`50` cells / `67,200` 15-min intervals), active alerts (`139 Critical · 325 High`), production detector (`lof_novelty`, `F1 0.875`), and explainer mode (`Template`).
- **Primary KPI trace**: Pick any cell (`CELL_001`–`CELL_050`), KPI, and window (`4D Test` or `14D Full`) with color-coded fault markers and hover details.
- **Correlated sector traces**: Synchronized `PRB Utilization (%)`, `DL Throughput (Mbps)`, `Drop Call Rate (%)`, and `Handover Success (%)` charts with red alert markers and `(i)` definitions.
- **Alert Density Matrix (Cell × Hour UTC)**: Click a cell ID to load its traces, or click any numbered tile (e.g., `CELL_001` at hour `19`, red `6`) to open a full breakdown in a new browser tab.

![Cell Telemetry and Alert Density Matrix](docs/ui_cell_telemetry.png)

### Cell × Hour Drill-Down (`/?view=hotspot&cell=CELL_001&hour=19`)

Opens in a new tab when you click any numbered tile in the Alert Density Matrix, showing why that slot is colored red, amber, or blue:
- **Density tier bar**: Shows the exact ratio (`6 / 8` network peak = `75.0%` → red tier `≥ 75%`) across all four threshold bands.
- **7-KPI deviation table**: Compares mean observed counters during the flagged intervals against that cell's normal baseline for the same UTC hour.
- **Flagged 15-min ROP list**: Every alert in that hour with its raw 7-KPI snapshot, top-3 z-score drivers, plain-English diagnosis, and `NEXT CHECK` (each with clickable `(i)` explanations).

![Cell-Hour Drill-Down](docs/ui_hotspot_forensics.png)

### 02 · Alert Triage (`/?tab=triage`)

- **Fault-class counters**: Totals for `Cell Outages`, `Traffic Congestion`, `RF Interference`, and `Handover Failures`.
- **Severity chart**: Grouped counts of `Critical` vs. `High` alerts per fault class.
- **Filterable incident queue**: Filter by cell, fault class, sort order (`Newest First` or `Highest Score`), and limit; each card shows top-3 KPI z-score chips, plain-English explanation, and `NEXT CHECK`.

![Alert Triage Queue](docs/ui_alert_triage.png)

### 03 · Live ROP Stream (`/?tab=stream`)

- **Emit Live 15-Min ROP Batch**: Pick a cell, fault scenario (`Nominal`, `RF Interference`, `Traffic Congestion`, `Cell Outage`, `Mobility Fault`), scope (`All 50 Cells` or `Single Cell`), and optional HTTPS webhook URL to post directly to `POST /ingest/rop`.
- **Public 4G LTE & CSV Connector**: Download the 7-KPI CSV template, stream 1 ROP interval of real operator data from the public 33-cell 4G LTE dataset in one click, or upload any custom CSV (auto-detects canonical 7-KPI, public 33-cell 4G LTE, and lettered ROP schemas).

For automated streaming from the CLI:
```bash
# Stream simulated 15-min ROP batches every 5 seconds
.venv/bin/python -m app.radio.feeder --mode simulated --interval 5 --batches 5

# Watch a directory for dropped PM CSV exports
.venv/bin/python -m app.radio.feeder --mode watch --watch-dir data/rop_inbox

# Replay any historical CSV one 15-min interval at a time
.venv/bin/python -m app.radio.feeder --mode replay --csv path/to/your_ran_kpis.csv
```

![Live ROP Stream](docs/ui_live_rop_stream.png)

### 04 · ML & Hardware (`/?tab=benchmarks`)

- **Primary 50-cell benchmark**: Full detector comparison table + Recall by Fault Class grouped bar chart.
- **Public 4G LTE validation**: Results on 36,904 rows of real operator data from the public dataset, with `N/A (no fault types)` shown honestly and source link in `(i)`.
- **CPU-only hardware benchmark**: Four summary KPI cards, full latency/size/memory table, and side-by-side Latency and Size/Memory bar charts.
- **Security controls**: Live status cards for API auth, SSRF webhook checks, injection/XSS protections, and request limits.

![ML and Hardware Benchmarks](docs/ui_ml_hardware_benchmark.png)

---

## Architecture

```mermaid
flowchart LR
    S1["Simulated 50-Cell ROPs"] --> F["ROP Feeder (app/radio/feeder.py)"]
    S2["Public 4G LTE / Operator CSVs"] --> F
    F --> API["FastAPI (app/radio/api.py + app/web_api.py)"]
    API --> ML["4 Unsupervised Detectors + CPU Benchmark"]
    ML --> EXP["KPI-Grounded Explainer + Webhook Guard"]
    EXP --> DB[("SQLite / PostgreSQL")]
    DB --> API --> UI["React + TypeScript Web UI (frontend/)"]
```

---

## REST API (`app/radio/api.py` + `app/web_api.py`)

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness check, loaded detector model, and database counts |
| `POST` | `/score` | Score a batch of cell KPI rows; returns score, flag, top-3 KPIs, cause, and explanation |
| `POST` | `/ingest/rop` | Score a 15-min ROP batch, persist KPIs and alerts, and optionally send an HTTPS webhook |
| `GET` | `/cells/{cell_id}/alerts` | Recent alerts for a specific cell (`?limit=20`) |
| `GET` | `/alerts/recent` | Newest alerts across all monitored cells (`?limit=25`) |
| `GET` | `/api/overview` | Live summary counts for the React Workspace Hub |
| `GET` | `/api/radio/telemetry/{cell_id}` | 15-min KPI traces and aligned anomaly markers (`?window=4d\|14d`) |
| `GET` | `/api/radio/heatmap` | Cell × Hour UTC alert density matrix |
| `GET` | `/api/radio/hotspot/{cell_id}/{hour}` | Cell-hour drill-down: tier threshold, 7-KPI deviations, and all alerts in that slot |
| `GET` | `/api/radio/alerts` | Filterable alert queue and cause/severity counts |
| `GET` | `/api/radio/benchmarks` | Primary eval, public 4G LTE eval, CPU hardware benchmark, and security status |
| `POST` | `/api/radio/emit-rop` · `/api/radio/stream-public-lte` · `/api/radio/upload-csv` | Live UI ingestion routes forwarding to `/ingest/rop` |

---

## Security Checks (`app/radio/security.py`)

- **API key auth**: Set `RADIO_API_KEY` to require constant-time `X-API-Key` verification (`401` on missing/invalid keys); left open locally when unset.
- **Webhook SSRF protection**: Outbound `webhook_url` requires `https://`, blocks `localhost`, private RFC1918 ranges, and cloud metadata IPs (`169.254.169.254`), checks DNS resolution, and supports `ALLOWED_WEBHOOK_HOSTS`.
- **Input validation & SQL safety**: `cell_id` is validated against `^[A-Za-z0-9_.\-]{1,64}$`, React escapes rendered text, and all database queries use SQLAlchemy ORM parameters.
- **Limits & headers**: Batch cap of `5,000` rows, CSV cap of `25 MB`, plus `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`.

---

## Also Included

Beyond the core Radio monitoring module, the same FastAPI server and React app also include three secondary modules backed by the shared SQL database:

- **SQL Q&A Co-Pilot** (`/?tab=copilot`, `POST /api/copilot/ask`): Answers plain-English questions against both the Radio tables (`cell_kpis`, `radio_alerts`) and the business tables (`operations_data`, `kpi_results`) without fabricated numbers.
- **Executive Business Dashboard** (`/?tab=executive`, `GET /api/business/executive`): Monthly revenue vs. costs, regional operating margins, and a department × region productivity table.
- **Forecasting & Incident Log** (`/?tab=forecast`, `GET /api/business/forecast`): 30-day Prophet forecast with 95% confidence bounds, Isolation Forest business incident log, and Markdown report export.

<details>
<summary>View secondary module screenshots (AI Co-Pilot, Executive BI, Forecasting)</summary>

![AI Co-Pilot](docs/ui_ai_copilot.png)
![Executive BI](docs/ui_executive_bi.png)
![Forecasting and Incident Log](docs/ui_forecast_control.png)

</details>

---

## Project Structure

```text
├── app/
│   ├── radio/             # Simulator, public dataset adapters, leak-free features,
│   │                      # 4 detectors, CPU benchmark (benchmark_hw.py), MLflow tracking,
│   │                      # FastAPI service, feeder, explainer, security checks
│   ├── web_api.py         # REST endpoints serving the React UI
│   ├── database/          # SQLAlchemy models (CellKPI, RadioAlert, OperationalData) & session
│   ├── ai_insights/       # SQL Q&A Co-Pilot
│   ├── analytics/         # Business KPI & Isolation Forest engines
│   ├── etl/               # Business CSV ETL pipeline
│   ├── forecasting/       # Prophet forecasting engine
│   └── reporting/         # Markdown summary exporter
├── frontend/              # React 18 + TypeScript + Tailwind CSS + Recharts web UI
├── docs/                  # Live Chrome screenshots embedded in this README
├── reports/               # Generated evaluation & hardware reports (radio_eval.md, radio_eval_public_lte.md, radio_hw_benchmark.md)
├── tests/                 # 23 pytest unit, leakage, API, feeder, dataset, hardware benchmark, Co-Pilot & security tests
└── .github/workflows/     # GitHub Actions CI (ruff + pytest)
```

*(Note: The old Radio Streamlit pages `pages/5_...` through `pages/8_...` have been removed and replaced by `frontend/`. Legacy business-only Streamlit scripts remain in `main.py` and `pages/1_...`–`pages/4_...`.)*

---

## Testing & CI

```bash
.venv/bin/ruff check app/radio app/web_api.py tests
.venv/bin/python -m pytest -q
npm --prefix frontend run build
```

GitHub Actions (`.github/workflows/ci.yml`) runs `ruff` and `pytest -q` on every push and pull request to `main`.
