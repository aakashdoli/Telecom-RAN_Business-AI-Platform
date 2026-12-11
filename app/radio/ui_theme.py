"""Shared industrial NOC theme, sub-navigation, and cached loaders for Radio Suite pages."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from app.database.models import CellKPI, RadioAlert
from app.database.session import SessionLocal, init_db
from app.radio.evaluate import DEFAULT_REPORT_JSON, run_evaluation
from app.radio.security import escape_html_text
from app.utils.navigation import render_top_nav
from app.utils.styles import apply_custom_styles

NOC_PLOTLY = dict(
    template="plotly_dark",
    paper_bgcolor="#0B1222",
    plot_bgcolor="#080E1B",
    font=dict(family="Inter, sans-serif", color="#9CB0CE", size=12),
    margin=dict(l=18, r=18, t=44, b=18),
    xaxis=dict(gridcolor="rgba(28, 43, 72, 0.65)", zeroline=False),
    yaxis=dict(gridcolor="rgba(28, 43, 72, 0.65)", zeroline=False),
)

KPI_LABELS = {
    "traffic_gb": "Traffic Volume (GB / 15-min)",
    "active_users": "Active Connected UEs",
    "prb_utilization_pct": "PRB Utilization (%)",
    "drop_call_rate_pct": "Drop Call Rate (%)",
    "handover_success_pct": "Handover Success Rate (%)",
    "avg_sinr_db": "Average SINR (dB)",
    "throughput_mbps": "DL User Throughput (Mbps)",
}

CAUSE_COLORS = {
    "outage": "#FF3B5C",
    "congestion": "#FFB020",
    "interference": "#A855F7",
    "handover_failure": "#00C2FF",
    "unusual_activity": "#FF6B4A",
}

PUBLIC_LTE_CSV = Path("data/public_lte_4g_cells.csv")
PUBLIC_LTE_REPORT_JSON = Path("reports/radio_eval_public_lte.json")
HW_BENCHMARK_REPORT_JSON = Path("reports/radio_hw_benchmark.json")

RADIO_SUBPAGES = [
    ("telemetry", "01 · Cell Telemetry", "pages/5_Radio_Network_Monitor.py"),
    ("triage", "02 · Alert Triage", "pages/6_Radio_Alert_Triage.py"),
    ("stream", "03 · Live ROP Stream", "pages/7_Radio_Live_Ingestion.py"),
    ("benchmark", "04 · ML & Security", "pages/8_Radio_Model_Benchmark.py"),
]


def apply_noc_theme() -> None:
    """Apply the dark industrial NOC stylesheet scoped strictly to Radio and Hub pages."""
    apply_custom_styles()
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600;700&display=swap');

        .stApp {
            background-color: #060A13 !important;
            color: #E6EDF7 !important;
        }
        .block-container {
            padding: 1.5rem 2.25rem 2.5rem 2.25rem !important;
            max-width: 1480px !important;
            margin: 0 auto !important;
        }
        .top-nav {
            background: #0B1120 !important;
            border: 1px solid #1B2845 !important;
            border-radius: 10px !important;
            margin: 0 0 0.85rem 0 !important;
            padding: 0.7rem 1.35rem !important;
        }
        .nav-brand span { color: #0082F0 !important; }
        .stButton > button {
            background: #0D1526 !important;
            color: #CBD5E1 !important;
            border: 1px solid #1E2E4D !important;
            border-radius: 6px !important;
            font-weight: 600 !important;
            font-size: 0.78rem !important;
            transition: all 0.16s ease !important;
        }
        .stButton > button:hover {
            background: rgba(0, 130, 240, 0.16) !important;
            border-color: #0082F0 !important;
            color: #FFFFFF !important;
            box-shadow: 0 0 0 1px rgba(0, 130, 240, 0.35) !important;
            transform: none !important;
        }
        .stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #0066CC 0%, #0082F0 100%) !important;
            border-color: #00A8FF !important;
            color: #FFFFFF !important;
        }

        .noc-subnav-label {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.65rem;
            font-weight: 700;
            color: #647A9C;
            letter-spacing: 0.14em;
            text-transform: uppercase;
            margin: 0.25rem 0 0.45rem 0;
        }

        .noc-banner {
            background: linear-gradient(135deg, #0A1326 0%, #0D1B35 55%, #071225 100%);
            border: 1px solid #1D3258;
            border-left: 4px solid #0082F0;
            border-radius: 10px;
            padding: 1.15rem 1.5rem;
            margin: 0.6rem 0 1.25rem 0;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 1rem;
        }
        .noc-signal-bars {
            display: inline-flex;
            flex-direction: column;
            gap: 4px;
            margin-right: 0.85rem;
        }
        .noc-bar {
            width: 22px;
            height: 4px;
            background: #0082F0;
            border-radius: 2px;
            transform: skewX(-24deg);
        }
        .noc-bar:nth-child(2) { background: #00A8FF; }
        .noc-bar:nth-child(3) { background: #00C2FF; }
        .noc-kicker {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.67rem;
            font-weight: 600;
            color: #00A8FF;
            letter-spacing: 0.14em;
            text-transform: uppercase;
            margin-bottom: 0.2rem;
        }
        .noc-title {
            font-size: 1.42rem;
            font-weight: 800;
            color: #F8FAFC;
            letter-spacing: -0.025em;
            line-height: 1.2;
        }
        .noc-subtitle {
            font-size: 0.82rem;
            color: #8CA0BF;
            margin-top: 0.22rem;
        }
        .noc-pills {
            display: flex;
            flex-wrap: wrap;
            gap: 0.5rem;
            align-items: center;
        }
        .noc-pill {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.69rem;
            font-weight: 600;
            padding: 0.32rem 0.68rem;
            border-radius: 5px;
            border: 1px solid #1E335A;
            background: rgba(13, 21, 38, 0.9);
            color: #CBD5E1;
        }
        .noc-pill-live {
            border-color: rgba(0, 208, 132, 0.45);
            background: rgba(0, 208, 132, 0.10);
            color: #00D084;
        }
        .noc-pill-sec {
            border-color: rgba(0, 130, 240, 0.45);
            background: rgba(0, 130, 240, 0.12);
            color: #60B8FF;
        }

        .noc-card {
            background: #0B1222;
            border: 1px solid #1B2A47;
            border-radius: 8px;
            padding: 1.1rem 1.2rem;
            position: relative;
            overflow: hidden;
        }
        .noc-card-accent {
            position: absolute;
            top: 0; left: 0; right: 0;
            height: 3px;
        }
        .noc-card-label {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.66rem;
            font-weight: 600;
            color: #7E92B2;
            letter-spacing: 0.10em;
            text-transform: uppercase;
            margin-bottom: 0.4rem;
        }
        .noc-card-val {
            font-family: 'JetBrains Mono', monospace;
            font-size: 1.7rem;
            font-weight: 700;
            color: #F8FAFC;
            line-height: 1.1;
        }
        .noc-card-sub {
            font-size: 0.75rem;
            color: #8CA0BF;
            margin-top: 0.38rem;
        }

        .noc-section {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.72rem;
            font-weight: 700;
            color: #00A8FF;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            padding-bottom: 0.42rem;
            margin: 1.15rem 0 0.85rem 0;
            border-bottom: 1px solid #1A2945;
        }

        .noc-panel {
            background: #0B1222;
            border: 1px solid #1B2A47;
            border-radius: 8px;
            padding: 1.1rem 1.3rem;
            margin-bottom: 0.9rem;
        }

        .noc-alert {
            background: #0B1222;
            border: 1px solid #1D2D4C;
            border-left: 4px solid #FF3B5C;
            border-radius: 7px;
            padding: 0.95rem 1.15rem;
            margin-bottom: 0.65rem;
        }
        .noc-alert-head {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 0.5rem;
        }
        .noc-cell-tag {
            font-family: 'JetBrains Mono', monospace;
            font-weight: 700;
            font-size: 0.88rem;
            color: #F8FAFC;
        }
        .noc-badge {
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.68rem;
            font-weight: 700;
            padding: 0.16rem 0.55rem;
            border-radius: 4px;
            letter-spacing: 0.05em;
            text-transform: uppercase;
        }
        .noc-kpi-chip {
            display: inline-block;
            font-family: 'JetBrains Mono', monospace;
            font-size: 0.7rem;
            color: #C7D7EE;
            background: #060B16;
            border: 1px solid #1D2E4F;
            border-radius: 4px;
            padding: 0.15rem 0.5rem;
            margin: 0.35rem 0.4rem 0 0;
        }
        .noc-action {
            font-size: 0.78rem;
            color: #93A8C7;
            margin-top: 0.45rem;
            padding-top: 0.4rem;
            border-top: 1px solid #15223B;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_radio_shell(active_key: str, title: str, subtitle: str, best_model_lbl: str = "LOF_NOVELTY") -> None:
    """Render clean brand header, single-row Radio Suite navigation, and NOC page banner."""
    apply_noc_theme()
    render_top_nav(show_links=False)

    cols = st.columns([0.75, 1.1, 1.05, 1.15, 1.05])
    with cols[0]:
        if st.button("← Hub", key=f"subnav_{active_key}_hub", use_container_width=True):
            st.switch_page("main.py")
    for col, (key, label, target_page) in zip(cols[1:], RADIO_SUBPAGES):
        with col:
            btn_type = "primary" if key == active_key else "secondary"
            if st.button(label, key=f"subnav_{active_key}_{key}", type=btn_type, use_container_width=True):
                if key != active_key:
                    st.switch_page(target_page)

    auth_state = "API KEY ENFORCED" if os.getenv("RADIO_API_KEY") else "LOCAL DEV MODE"
    st.markdown(
        f"""
        <div class="noc-banner">
          <div style="display:flex;align-items:center;">
            <div class="noc-signal-bars">
              <div class="noc-bar"></div>
              <div class="noc-bar"></div>
              <div class="noc-bar"></div>
            </div>
            <div>
              <div class="noc-kicker">TELECOM RAN &amp; BUSINESS AI PLATFORM · 4G / 5G CELL TELEMETRY</div>
              <div class="noc-title">{escape_html_text(title)}</div>
              <div class="noc-subtitle">{escape_html_text(subtitle)}</div>
            </div>
          </div>
          <div class="noc-pills">
            <span class="noc-pill noc-pill-live">● ENGINE ONLINE · {escape_html_text(best_model_lbl.upper())}</span>
            <span class="noc-pill noc-pill-sec">SECURED · {escape_html_text(auth_state)}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=120)
def load_json_report(path_str: str) -> dict | None:
    path = Path(path_str)
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


@st.cache_data(ttl=60)
def load_radio_cells() -> list[str]:
    init_db()
    db = SessionLocal()
    try:
        rows = db.query(CellKPI.cell_id).distinct().order_by(CellKPI.cell_id).all()
        return [r[0] for r in rows]
    finally:
        db.close()


@st.cache_data(ttl=60)
def load_cell_series(cell_id: str) -> pd.DataFrame:
    db = SessionLocal()
    try:
        rows = (
            db.query(CellKPI)
            .filter(CellKPI.cell_id == cell_id)
            .order_by(CellKPI.timestamp)
            .all()
        )
        return pd.DataFrame(
            [
                {
                    "timestamp": r.timestamp,
                    "cell_id": r.cell_id,
                    "traffic_gb": r.traffic_gb,
                    "active_users": r.active_users,
                    "prb_utilization_pct": r.prb_utilization_pct,
                    "drop_call_rate_pct": r.drop_call_rate_pct,
                    "handover_success_pct": r.handover_success_pct,
                    "avg_sinr_db": r.avg_sinr_db,
                    "throughput_mbps": r.throughput_mbps,
                    "is_anomaly": int(bool(r.is_anomaly)),
                    "anomaly_type": r.anomaly_type,
                }
                for r in rows
            ]
        )
    finally:
        db.close()


@st.cache_data(ttl=60)
def load_all_alerts() -> pd.DataFrame:
    init_db()
    db = SessionLocal()
    try:
        rows = db.query(RadioAlert).order_by(RadioAlert.timestamp.desc(), RadioAlert.id.desc()).all()
        if not rows:
            return pd.DataFrame()
        return pd.DataFrame(
            [
                {
                    "id": r.id,
                    "timestamp": pd.to_datetime(r.timestamp),
                    "cell_id": r.cell_id,
                    "model_name": r.model_name,
                    "anomaly_score": r.anomaly_score,
                    "severity": r.severity,
                    "likely_cause": r.likely_cause,
                    "actual_anomaly_type": r.actual_anomaly_type,
                    "top_kpis": r.top_kpis or [],
                    "explanation": r.explanation,
                    "next_check": r.next_check or "",
                    "explanation_source": r.explanation_source,
                }
                for r in rows
            ]
        )
    finally:
        db.close()


def ensure_radio_data_ready() -> tuple[list[str], pd.DataFrame, dict]:
    """Load cells, alerts, and benchmark JSON; offer 1-click offline init if empty."""
    cells = load_radio_cells()
    alerts_df = load_all_alerts()
    eval_summary = load_json_report(str(DEFAULT_REPORT_JSON))
    if not cells or eval_summary is None:
        st.warning(
            "Radio Network KPI database or evaluation report has not been generated yet. "
            "Click below to run the offline evaluation pipeline (`python -m app.radio.evaluate`)."
        )
        if st.button("Initialize RAN Data & Run Detector Benchmark", type="primary"):
            with st.spinner("Simulating 50 cells over 14 days, fitting 4 detectors, and scoring alerts..."):
                run_evaluation(log_mlflow=False, persist_db=True)
                st.cache_data.clear()
                st.rerun()
        st.stop()
    return cells, alerts_df, eval_summary
