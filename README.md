# 💎 Enterprise SaaS Analytics & AI Co-Pilot

A state-of-the-art, end-to-end business intelligence platform designed for the modern enterprise. This suite transforms raw operational data into executive-level insights using advanced ETL, SQL warehousing, and a semantic AI Co-Pilot.

## 🚀 Killer Features

- **🤖 AI Co-Pilot**: "Ask Your Business Data" anything using natural language.
- **✨ Premium SaaS UI**: Modern glassmorphism design system inspired by Stripe and Datadog.
- **📈 Advanced Analytics**: MoM/YoY growth tracking, Business Health Scoring, and Trend Decomposition.
- **🔮 Predictive Intelligence**: 30-day automated revenue forecasting and statistical anomaly detection.
- **🏢 Multi-Dimensional Modeling**: Deep dives into Region, Department, Inventory, and Employee Productivity.
- **🔐 Enterprise Security**: Secure authentication and session-level data protection.

## 🛠 Tech Stack

- **UI/UX**: Streamlit, Custom CSS (Glassmorphism), Plotly Premium
- **Data Engineering**: Python, Pandas (v3.0+), NumPy
- **Database**: SQLAlchemy, PostgreSQL / SQLite
- **AI/ML**: Scikit-learn, Semantic Reasoning Engine
- **DevOps**: Docker, Docker Compose

## 🏗 Architecture

```mermaid
graph TD
    A[Raw CSV/Excel Data] -->|Automated ETL| B(SQL Data Warehouse)
    B --> C{Analytics Engines}
    C -->|KPI Engine| D[Business Health Scoring]
    C -->|ML Engine| E[Forecasting & Anomalies]
    C -->|AI Co-Pilot| F[Natural Language Querying]
    D & E & F --> G[Premium SaaS UI]
```

## 📂 Project Structure

```text
business-analytics-dashboard/
├── app/
│   ├── analytics/      # Advanced KPI & Anomaly detection
│   ├── ai_insights/    # AI Co-Pilot semantic engine
│   ├── database/       # SQLAlchemy models (incl. CellKPI & RadioAlert)
│   ├── radio/          # Radio Network KPI simulator, features, ML detectors, MLflow, FastAPI, explainer
│   ├── utils/          # Styling system & data generation
│   └── etl/            # High-performance ETL pipeline
├── pages/              # Business Suite (1–4) + Ericsson NOC Radio Suite (5–8)
├── reports/            # Generated evaluation reports (radio_eval.md)
├── tests/              # Pytest unit & API test suite
├── main.py             # Entry point & Security
├── Dockerfile          # Production container
└── docker-compose.yml  # Full-stack orchestration (DB + Streamlit + FastAPI)
```

## 🚥 Quick Start

### 1. Docker (Recommended)
```bash
docker compose up --build
```

### 2. Local
```bash
python3 -m pip install -r requirements.txt
streamlit run main.py
```

## 📈 Usage
1. **Login**: `admin` / `admin123`.
2. **AI Co-Pilot**: Ask business questions (*"Which region has the highest revenue?"*) **or** Radio Network questions (*"Give me a radio network status overview"*, *"Tell me about CELL_027"*, *"Explain recent radio interference alerts"*).
3. **Executive Dashboard**: View global health scores and growth metrics.
4. **Radio Network Suite**: Click **📡 Radio Monitor** from the top bar, then switch cleanly across 4 single-purpose Ericsson NOC screens:
   - **1. Cell Telemetry** (`pages/5_Radio_Network_Monitor.py`) — KPI traces, correlated sector signatures & alert heatmap
   - **2. Alert Triage** (`pages/6_Radio_Alert_Triage.py`) — Fault breakdown & plain-English incident cards with next checks
   - **3. Live ROP Stream** (`pages/7_Radio_Live_Ingestion.py`) — Emit live 15-min ROP batches, stream custom/public 4G LTE CSVs & test webhooks
   - **4. ML & Security** (`pages/8_Radio_Model_Benchmark.py`) — 4-detector benchmark, real 33-cell 4G LTE validation & security controls

---

## 📡 Radio Network KPI Monitor

Detects and explains 4G/5G Radio Access Network (RAN) cell anomalies across 7 telecom KPIs (`traffic_gb`, `active_users`, `prb_utilization_pct`, `drop_call_rate_pct`, `handover_success_pct`, `avg_sinr_db`, `throughput_mbps`) using leak-free rolling and weekly z-score features.
Benchmarks four unsupervised detectors (Rolling Z-Score, Isolation Forest, Local Outlier Factor `novelty=True`, and an MLP Autoencoder) with local MLflow experiment tracking, confusion matrices, and a FastAPI real-time scoring service.
Generates grounded, plain-English operator triage cards with likely root cause (`outage`, `congestion`, `interference`, `handover_failure`) and next checks—running 100% offline via deterministic templates or optionally enhanced with Gemini / AWS Bedrock when credentials are configured.

![Radio Network KPI Monitor Overview](docs/radio_monitor_screenshot.png)

> **Data Transparency Note**: The benchmark metrics below are measured on **simulated 15-minute radio cell KPI data** (`50` cells × `14` days = `67,200` rows, `seed=42`) with physically coupled diurnal/weekly patterns and **injected labelled anomalies (~2.0%)** across all four fault classes. You can pass any real public dataset with the same schema via `python -m app.radio.evaluate --csv path/to/radio_kpis.csv`.

### How to Run

```bash
# 1. Generate data, run 10d train / 4d test benchmark, log to MLflow, and load SQLite/Postgres
python -m app.radio.evaluate

# 2. View MLflow experiment runs, parameters, metrics, and confusion matrices
mlflow ui

# 3. Start the FastAPI scoring & alert service (POST /score, GET /cells/{cell_id}/alerts, GET /health)
uvicorn app.radio.api:app --reload

# 4. Launch the Streamlit dashboard (navigate to 📡 Radio Monitor)
streamlit run main.py

# 5. Stream live 15-min ROP batches into FastAPI /ingest/rop (pluggable source adapters)
python -m app.radio.feeder --mode simulated --interval 5 --batches 5
python -m app.radio.feeder --mode watch --watch-dir data/rop_inbox        # ENM file-drop pattern
python -m app.radio.feeder --mode replay --csv path/to/your_ran_kpis.csv # Replay your own CSV
```

### Live 15-Min ROP Stream Architecture (Plug-and-Play Connector)

```text
Cell Tower Counters (15-min ROP)
   ├── SimulatedROPSource      (built-in live telecom stream)
   ├── CSVDropFolderROPSource  (watches inbox folder like Ericsson ENM PM exports)
   ├── CSVReplayROPSource      (replays any real CSV one 15-min ROP at a time)
   └── Custom ENM / Kafka ROPSource (implement 1 method: next_batch())
         │
         ▼  HTTP POST /ingest/rop
   FastAPI Scoring Engine (app/radio/api.py)
         ├── Real-time ML scoring + top contributing KPIs
         ├── Grounded plain-English diagnosis & next check
         ├── Persists to SQLite / PostgreSQL (cell_kpis + radio_alerts)
         └── Optional Webhook dispatch (Slack / Teams / ServiceNow via ALERT_WEBHOOK_URL)
```

You can also upload your own CSV or emit live ROP fault scenarios directly from the **⚡ Live ROP Ingestion** tab inside **📡 Radio Monitor**.

### Benchmark Results (`reports/radio_eval.md`)

Evaluated strictly on the chronological **4-day test split** (`19,200` rows, `384` true anomalies; scalers and thresholds fitted on the first `10` days only):

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | Fit (s) |
|---|---:|---:|---:|---:|---:|---:|
| `lof_novelty` | 0.7996 | 0.9661 | 0.8750 | 0.9727 | 0.9994 | 0.36 |
| `rolling_zscore` | 0.7134 | 0.9010 | 0.7963 | 0.8273 | 0.9966 | 0.00 |
| `isolation_forest` | 0.7115 | 0.7708 | 0.7400 | 0.8577 | 0.9969 | 0.88 |
| `mlp_autoencoder` | 0.4592 | 0.7318 | 0.5643 | 0.6820 | 0.9916 | 1.55 |

#### Recall per Anomaly Type (Test Split)

| Model | outage | congestion | interference | handover_failure |
|---|---:|---:|---:|---:|
| `lof_novelty` | 1.0000 | 0.8817 | 0.9792 | 1.0000 |
| `rolling_zscore` | 1.0000 | 0.6774 | 0.9167 | 1.0000 |
| `isolation_forest` | 1.0000 | 1.0000 | 0.7708 | 0.2826 |
| `mlp_autoencoder` | 1.0000 | 0.8817 | 0.0417 | 1.0000 |

#### Alert Explanation Cause-Match Rate

- **Mode**: Offline `template` fallback (no `GEMINI_API_KEY` / AWS Bedrock key required; live LLM enabled automatically when credentials are set)
- **True-Positive Test Alerts (`lof_novelty`)**: `371 / 371` (**100.0%**)
- **All Injected Test Anomalies**: `384 / 384` (**100.0%**)

### Public Operator Dataset Support & Real-Data Validation

`app/radio/public_datasets.py` automatically detects and maps:
- **Public 33-Cell 4G LTE OSS Dataset** (`Time;CellName;PRBUsageUL;PRBUsageDL;meanThr_DL;...;Unusual`, 36,904 real commercial cell rows)
- **Ericsson Outlier Nexus (`EON1-Cell-U`)** 15-minute ROP KPI tables (`Timestamp`, `A..J` + anomaly labels)
- **Canonical 7-KPI CSVs**

> **Honest Real-Data Note**: When evaluated on the public 33-cell 4G LTE OSS dataset (`25,308` train / `11,596` test rows), the operator's `Unusual` label occurs in **27.5%** of all intervals (frequent operational regime shifts rather than rare ~2% tail faults). Unsupervised outlier detectors therefore score PR-AUC `0.271–0.287` (vs. `0.973` on rare 2% faults), confirming that high-prevalence labels require supervised classification in production while unsupervised models target rare tail faults.

### Security Controls (`app/radio/security.py`)

- **API Authentication**: Set `RADIO_API_KEY` to enforce constant-time `X-API-Key` verification (`401 Unauthorized` on missing/invalid keys); stays open for frictionless offline local demos when unset.
- **SSRF Protection on Alert Webhooks**: `webhook_url` enforces `https://`, blocks `localhost`, RFC1918 private networks, and cloud metadata IPs (`169.254.169.254`), and supports an explicit `ALLOWED_WEBHOOK_HOSTS` allowlist.
- **Injection & XSS Defense**: Strict `cell_id` regex validation (`^[A-Za-z0-9_.-]{1,64}$`), SQLAlchemy parameterized ORM queries (zero raw SQL), HTML escaping on all dynamic UI alert cards, batch/upload size limits (`5,000` rows / `25 MB`), and defensive HTTP headers (`X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`).

---
*Transforming Data into Decision Intelligence.*
