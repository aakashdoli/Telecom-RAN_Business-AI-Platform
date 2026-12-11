"""Workspace Hub Landing Page — Unified Launcher for Radio Intelligence & Enterprise Analytics."""

import json
from datetime import datetime
from pathlib import Path

import streamlit as st
from sqlalchemy import func

from app.database.models import AnomalyLog, CellKPI, ForecastResult, KPIResult, OperationalData, RadioAlert
from app.database.session import SessionLocal, init_db
from app.radio.evaluate import DEFAULT_REPORT_JSON
from app.radio.ui_theme import apply_ericsson_noc_theme
from app.utils.navigation import render_top_nav

st.set_page_config(
    page_title="Decision Intelligence Hub · Enterprise & RAN",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

apply_ericsson_noc_theme()

st.markdown(
    """
    <style>
    .hub-card {
        background: linear-gradient(160deg, #0C1426 0%, #09101E 100%);
        border: 1px solid #1C2B4B;
        border-radius: 12px;
        padding: 1.45rem 1.55rem 1.15rem 1.55rem;
        margin-bottom: 0.75rem;
        position: relative;
        overflow: hidden;
        min-height: 215px;
    }
    .hub-card-top {
        position: absolute;
        top: 0; left: 0; right: 0;
        height: 4px;
    }
    .hub-cat {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.66rem;
        font-weight: 700;
        letter-spacing: 0.13em;
        text-transform: uppercase;
        margin-bottom: 0.35rem;
    }
    .hub-title {
        font-size: 1.25rem;
        font-weight: 800;
        color: #F8FAFC;
        letter-spacing: -0.02em;
        margin-bottom: 0.45rem;
    }
    .hub-desc {
        font-size: 0.84rem;
        color: #93A8C7;
        line-height: 1.55;
        margin-bottom: 1rem;
    }
    .hub-stats {
        display: flex;
        flex-wrap: wrap;
        gap: 0.55rem;
    }
    .hub-stat-pill {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        font-weight: 600;
        color: #DCE7F7;
        background: #060B16;
        border: 1px solid #1C2E4F;
        border-radius: 5px;
        padding: 0.25rem 0.6rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

render_top_nav()

# ── Load Real Live Metrics from SQLite / Postgres ──────────────────────────────
init_db()
db = SessionLocal()
try:
    radio_cells = int(db.query(func.count(func.distinct(CellKPI.cell_id))).scalar() or 0)
    radio_alerts = int(db.query(func.count(RadioAlert.id)).scalar() or 0)
    radio_critical = int(
        db.query(func.count(RadioAlert.id)).filter(RadioAlert.severity == "Critical").scalar() or 0
    )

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
health_kpi = kpis.get("Business Health")
rev_str = f"${rev_kpi.value / 1_000_000:.2f}M" if rev_kpi else "N/A"
gm_str = f"{gm_kpi.value:.1f}%" if gm_kpi else "N/A"
health_str = f"{health_kpi.value:.1f}/95" if health_kpi else "N/A"

# ── Unified Platform Hub Header ────────────────────────────────────────────────
now_str = datetime.now().strftime("%d %b %Y · %H:%M")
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
          <div class="noc-kicker">UNIFIED DECISION INTELLIGENCE PLATFORM · {now_str}</div>
          <div class="noc-title">Select a Workspace</div>
          <div class="noc-subtitle">Choose a focused domain below — 4G/5G Radio Network Monitoring, Unified AI Co-Pilot, Executive Business Analytics, or Forecasting &amp; Control.</div>
        </div>
      </div>
      <div class="noc-pills">
        <span class="noc-pill noc-pill-live">● RAN: {radio_cells} Cells · {radio_alerts:,} Alerts</span>
        <span class="noc-pill noc-pill-sec">💼 Enterprise: {rev_str} Rev · {gm_str} Margin</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ── Row 1: Radio Network Intelligence + Unified AI Co-Pilot ───────────────────
r1_left, r1_right = st.columns(2, gap="large")

with r1_left:
    st.markdown(
        f"""
        <div class="hub-card">
          <div class="hub-card-top" style="background:linear-gradient(90deg,#0066CC,#00C2FF);"></div>
          <div class="hub-cat" style="color:#00A8FF;">WORKSPACE 01 · TELECOM RAN OPERATIONS</div>
          <div class="hub-title">📡 Radio Network Intelligence (4G/5G)</div>
          <div class="hub-desc">
            Monitor 15-minute cell tower KPIs, diagnose outages, congestion, RF interference, and handover failures in plain English,
            stream live ROP batches or public 4G LTE data, and inspect ML benchmarks &amp; security controls.
          </div>
          <div class="hub-stats">
            <span class="hub-stat-pill">{radio_cells} Radio Cells</span>
            <span class="hub-stat-pill" style="color:#FF6B81;">{radio_critical} Critical / {radio_alerts} Alerts</span>
            <span class="hub-stat-pill" style="color:#00D084;">{best_model_str} · {best_f1_str}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    rb1, rb2 = st.columns(2)
    with rb1:
        if st.button("📡 1. Cell Telemetry", type="primary", use_container_width=True, key="hub_r1"):
            st.switch_page("pages/5_Radio_Network_Monitor.py")
        if st.button("⚡ 3. Live ROP Stream", use_container_width=True, key="hub_r3"):
            st.switch_page("pages/7_Radio_Live_Ingestion.py")
    with rb2:
        if st.button("🚨 2. Alert Triage", use_container_width=True, key="hub_r2"):
            st.switch_page("pages/6_Radio_Alert_Triage.py")
        if st.button("🏆 4. ML & Security", use_container_width=True, key="hub_r4"):
            st.switch_page("pages/8_Radio_Model_Benchmark.py")

with r1_right:
    st.markdown(
        """
        <div class="hub-card">
          <div class="hub-card-top" style="background:linear-gradient(90deg,#00C2FF,#00D084);"></div>
          <div class="hub-cat" style="color:#00C2FF;">WORKSPACE 02 · CONVERSATIONAL INTELLIGENCE</div>
          <div class="hub-title">🤖 Unified AI Co-Pilot (Business + RAN)</div>
          <div class="hub-desc">
            Ask plain-English questions directly against the live SQL database — covers both <strong>4G/5G Radio Tower alerts</strong>
            and <strong>Enterprise Financial &amp; Operational metrics</strong> with zero invented numbers.
          </div>
          <div class="hub-stats">
            <span class="hub-stat-pill">"Tell me about CELL_027"</span>
            <span class="hub-stat-pill">"Explain radio interference"</span>
            <span class="hub-stat-pill">"Top cost drivers?"</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("🤖 Launch Unified AI Co-Pilot", type="primary", use_container_width=True, key="hub_copilot"):
        st.switch_page("pages/4_AI_Co_Pilot.py")

st.markdown("<div style='height:0.9rem;'></div>", unsafe_allow_html=True)

# ── Row 2: Executive Business Analytics + Forecasting & Operations Control ────
r2_left, r2_right = st.columns(2, gap="large")

with r2_left:
    st.markdown(
        f"""
        <div class="hub-card">
          <div class="hub-card-top" style="background:linear-gradient(90deg,#00D084,#10B981);"></div>
          <div class="hub-cat" style="color:#00D084;">WORKSPACE 03 · CORPORATE BI</div>
          <div class="hub-title">📊 Executive Business Analytics</div>
          <div class="hub-desc">
            Track global revenue, gross &amp; operating margins, regional health across APAC, EMEA, LATAM, and North America,
            and department cost-to-productivity efficiency.
          </div>
          <div class="hub-stats">
            <span class="hub-stat-pill">Revenue {rev_str}</span>
            <span class="hub-stat-pill">Gross Margin {gm_str}</span>
            <span class="hub-stat-pill">Health {health_str}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("📊 Open Executive Dashboard", use_container_width=True, key="hub_exec"):
        st.switch_page("pages/1_Executive_Summary.py")

with r2_right:
    st.markdown(
        f"""
        <div class="hub-card">
          <div class="hub-card-top" style="background:linear-gradient(90deg,#FFB020,#F59E0B);"></div>
          <div class="hub-cat" style="color:#FFB020;">WORKSPACE 04 · FORECASTING &amp; ETL</div>
          <div class="hub-title">🔮 Forecasting &amp; Operations Control</div>
          <div class="hub-desc">
            View 30-day Prophet revenue &amp; cost forecasts with 95% confidence bands, inspect business incident logs,
            upload enterprise CSV extracts, run the ETL suite, and export executive Markdown reports.
          </div>
          <div class="hub-stats">
            <span class="hub-stat-pill">{ops_rows:,} Warehouse Rows</span>
            <span class="hub-stat-pill">{forecast_rows} Forecast Points</span>
            <span class="hub-stat-pill">{biz_anomalies} Business Incidents</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    fb1, fb2 = st.columns(2)
    with fb1:
        if st.button("🔮 Open Forecast & ML", use_container_width=True, key="hub_fc"):
            st.switch_page("pages/2_Forecasting_&_Anomalies.py")
    with fb2:
        if st.button("⚙️ Open Control Center", use_container_width=True, key="hub_ctrl"):
            st.switch_page("pages/3_Data_Management.py")
