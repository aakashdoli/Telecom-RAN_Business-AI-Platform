"""Minimalist Workspace Hub — Clean 4-Card Launcher with Zero Icon Clutter."""

import json
from datetime import datetime
from pathlib import Path

import streamlit as st
from sqlalchemy import func

from app.database.models import AnomalyLog, CellKPI, ForecastResult, KPIResult, OperationalData, RadioAlert
from app.database.session import SessionLocal, init_db
from app.radio.evaluate import DEFAULT_REPORT_JSON
from app.radio.ui_theme import apply_noc_theme
from app.utils.navigation import render_top_nav

st.set_page_config(
    page_title="Telecom RAN & Business AI Platform",
    layout="wide",
    initial_sidebar_state="collapsed",
)

apply_noc_theme()

st.markdown(
    """
    <style>
    .hub-intro {
        padding: 0.4rem 0 1.25rem 0;
        border-bottom: 1px solid #18253E;
        margin-bottom: 1.5rem;
        display: flex;
        justify-content: space-between;
        align-items: flex-end;
        flex-wrap: wrap;
        gap: 1rem;
    }
    .hub-heading {
        font-size: 1.65rem;
        font-weight: 800;
        color: #F8FAFC;
        letter-spacing: -0.03em;
        line-height: 1.15;
    }
    .hub-sub {
        font-size: 0.86rem;
        color: #8CA0BF;
        margin-top: 0.3rem;
    }
    .hub-card {
        background: #0B1222;
        border: 1px solid #1B2A47;
        border-radius: 10px;
        padding: 1.35rem 1.45rem;
        margin-bottom: 0.65rem;
        position: relative;
        overflow: hidden;
        min-height: 175px;
    }
    .hub-card-top {
        position: absolute;
        top: 0; left: 0; right: 0;
        height: 3px;
    }
    .hub-cat {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.66rem;
        font-weight: 700;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        margin-bottom: 0.4rem;
    }
    .hub-title {
        font-size: 1.2rem;
        font-weight: 700;
        color: #F8FAFC;
        letter-spacing: -0.02em;
        margin-bottom: 0.4rem;
    }
    .hub-desc {
        font-size: 0.84rem;
        color: #8CA0BF;
        line-height: 1.5;
        margin-bottom: 0.9rem;
    }
    .hub-meta {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        color: #CBD5E1;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# Brand header only — no redundant 6-button bar above the 4 workspace cards
render_top_nav(show_links=False)

# ── Load Live Database Metrics ─────────────────────────────────────────────────
init_db()
db = SessionLocal()
try:
    radio_cells = int(db.query(func.count(func.distinct(CellKPI.cell_id))).scalar() or 0)
    radio_alerts = int(db.query(func.count(RadioAlert.id)).scalar() or 0)
    kpis = {k.name: k for k in db.query(KPIResult).all()}
    ops_rows = int(db.query(func.count(OperationalData.id)).scalar() or 0)
    biz_anomalies = int(db.query(func.count(AnomalyLog.id)).scalar() or 0)
    forecast_rows = int(db.query(func.count(ForecastResult.id)).scalar() or 0)
finally:
    db.close()

best_f1_str = "N/A"
best_model_str = "lof_novelty"
if Path(DEFAULT_REPORT_JSON).exists():
    rep = json.loads(Path(DEFAULT_REPORT_JSON).read_text(encoding="utf-8"))
    if rep.get("results"):
        best_model_str = rep["results"][0]["model"]
        best_f1_str = f"F1 {rep['results'][0]['f1']:.3f}"

rev_kpi = kpis.get("Total Revenue")
gm_kpi = kpis.get("Gross Margin")
rev_str = f"${rev_kpi.value / 1_000_000:.2f}M" if rev_kpi else "N/A"
gm_str = f"{gm_kpi.value:.1f}%" if gm_kpi else "N/A"
now_str = datetime.now().strftime("%d %b %Y · %H:%M")

# ── Minimal Header ─────────────────────────────────────────────────────────────
st.markdown(
    f"""
    <div class="hub-intro">
      <div style="display:flex;align-items:center;">
        <div class="noc-signal-bars">
          <div class="noc-bar"></div>
          <div class="noc-bar"></div>
          <div class="noc-bar"></div>
        </div>
        <div>
          <div class="noc-kicker">TELECOM RAN &amp; BUSINESS AI PLATFORM · {now_str}</div>
          <div class="hub-heading">Select a Workspace</div>
          <div class="hub-sub">Choose a module to open. Each workspace focuses on one domain without clutter.</div>
        </div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ── Clean 2x2 Workspace Cards ──────────────────────────────────────────────────
r1_left, r1_right = st.columns(2, gap="large")

with r1_left:
    st.markdown(
        f"""
        <div class="hub-card">
          <div class="hub-card-top" style="background:#0082F0;"></div>
          <div class="hub-cat" style="color:#00A8FF;">01 · TELECOM RAN OPERATIONS</div>
          <div class="hub-title">Radio Network Intelligence</div>
          <div class="hub-desc">
            4G/5G cell KPI monitoring, plain-English fault triage, live 15-min ROP streaming, and ML model benchmarks.
          </div>
          <div class="hub-meta">{radio_cells} Cells &nbsp;·&nbsp; {radio_alerts:,} Alerts &nbsp;·&nbsp; {best_model_str} ({best_f1_str})</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.link_button(
        "Open Radio Network Suite (React UI)",
        "http://127.0.0.1:8000/?tab=telemetry",
        type="primary",
        use_container_width=True,
    )

with r1_right:
    st.markdown(
        """
        <div class="hub-card">
          <div class="hub-card-top" style="background:#00C2FF;"></div>
          <div class="hub-cat" style="color:#00C2FF;">02 · CONVERSATIONAL INTELLIGENCE</div>
          <div class="hub-title">Unified AI Co-Pilot</div>
          <div class="hub-desc">
            Ask plain-English questions directly against both the 4G/5G Radio Alert database and the Enterprise Data Warehouse.
          </div>
          <div class="hub-meta">Try: "Tell me about CELL_027" &nbsp;·&nbsp; "Top cost drivers?"</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Open AI Co-Pilot", type="primary", use_container_width=True, key="hub_copilot"):
        st.switch_page("pages/4_AI_Co_Pilot.py")

st.markdown("<div style='height:1rem;'></div>", unsafe_allow_html=True)

r2_left, r2_right = st.columns(2, gap="large")

with r2_left:
    st.markdown(
        f"""
        <div class="hub-card">
          <div class="hub-card-top" style="background:#00D084;"></div>
          <div class="hub-cat" style="color:#00D084;">03 · CORPORATE BI</div>
          <div class="hub-title">Executive Business Analytics</div>
          <div class="hub-desc">
            Global revenue, gross and operating margins, regional performance, and department efficiency scorecards.
          </div>
          <div class="hub-meta">Revenue {rev_str} &nbsp;·&nbsp; Gross Margin {gm_str} &nbsp;·&nbsp; 4 Regions</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Open Executive Dashboard", use_container_width=True, key="hub_exec"):
        st.switch_page("pages/1_Executive_Summary.py")

with r2_right:
    st.markdown(
        f"""
        <div class="hub-card">
          <div class="hub-card-top" style="background:#FFB020;"></div>
          <div class="hub-cat" style="color:#FFB020;">04 · FORECASTING &amp; ETL</div>
          <div class="hub-title">Forecasting &amp; Operations Control</div>
          <div class="hub-desc">
            30-day Prophet forecasts, business anomaly logs, CSV data ingestion pipelines, and Markdown report exports.
          </div>
          <div class="hub-meta">{ops_rows:,} Records &nbsp;·&nbsp; {forecast_rows} Forecasts &nbsp;·&nbsp; {biz_anomalies} Incidents</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    fc1, fc2 = st.columns(2)
    with fc1:
        if st.button("Forecast & ML", use_container_width=True, key="hub_fc"):
            st.switch_page("pages/2_Forecasting_&_Anomalies.py")
    with fc2:
        if st.button("Control Center", use_container_width=True, key="hub_ctrl"):
            st.switch_page("pages/3_Data_Management.py")
