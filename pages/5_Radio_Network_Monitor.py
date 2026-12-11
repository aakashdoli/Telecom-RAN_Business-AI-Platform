import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.database.models import CellKPI, RadioAlert
from app.database.session import SessionLocal, init_db
from app.radio.evaluate import DEFAULT_REPORT_JSON, run_evaluation
from app.radio.feeder import SimulatedROPSource
from app.radio.public_datasets import load_public_or_canonical_csv
from app.radio.security import MAX_CSV_UPLOAD_BYTES, escape_html_text
from app.radio.simulate import ANOMALY_TYPES, KPI_COLUMNS
from app.utils.navigation import render_top_nav
from app.utils.styles import apply_custom_styles

st.set_page_config(
    page_title="RAN Operations Intelligence · Radio KPI Monitor",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="collapsed",
)
apply_custom_styles()

# ── Ericsson-Inspired Industrial NOC Theme Overrides (Scoped to This Page Only) ──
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
    /* Fix top-nav offset cleanly so nothing is clipped */
    .top-nav {
        background: #0B1120 !important;
        border: 1px solid #1B2845 !important;
        border-radius: 10px !important;
        margin: 0 0 1rem 0 !important;
        padding: 0.75rem 1.4rem !important;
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

    /* Ericsson NOC Command Banner */
    .noc-banner {
        background: linear-gradient(135deg, #0A1326 0%, #0D1B35 55%, #071225 100%);
        border: 1px solid #1D3258;
        border-left: 4px solid #0082F0;
        border-radius: 10px;
        padding: 1.25rem 1.6rem;
        margin-bottom: 1.25rem;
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
        vertical-align: middle;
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
        font-size: 0.68rem;
        font-weight: 600;
        color: #00A8FF;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        margin-bottom: 0.25rem;
    }
    .noc-title {
        font-size: 1.48rem;
        font-weight: 800;
        color: #F8FAFC;
        letter-spacing: -0.025em;
        line-height: 1.2;
    }
    .noc-subtitle {
        font-size: 0.82rem;
        color: #8CA0BF;
        margin-top: 0.25rem;
    }
    .noc-pills {
        display: flex;
        flex-wrap: wrap;
        gap: 0.5rem;
        align-items: center;
    }
    .noc-pill {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.7rem;
        font-weight: 600;
        padding: 0.34rem 0.7rem;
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

    /* Telemetry KPI Cards */
    .noc-card {
        background: #0B1222;
        border: 1px solid #1B2A47;
        border-radius: 8px;
        padding: 1.15rem 1.25rem;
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
        font-size: 0.67rem;
        font-weight: 600;
        color: #7E92B2;
        letter-spacing: 0.10em;
        text-transform: uppercase;
        margin-bottom: 0.45rem;
    }
    .noc-card-val {
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.75rem;
        font-weight: 700;
        color: #F8FAFC;
        line-height: 1.1;
    }
    .noc-card-sub {
        font-size: 0.76rem;
        color: #8CA0BF;
        margin-top: 0.4rem;
    }

    /* Section Dividers */
    .noc-section {
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72rem;
        font-weight: 700;
        color: #00A8FF;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        padding-bottom: 0.45rem;
        margin: 1.1rem 0 0.85rem 0;
        border-bottom: 1px solid #1A2945;
    }

    /* Panel Container */
    .noc-panel {
        background: #0B1222;
        border: 1px solid #1B2A47;
        border-radius: 8px;
        padding: 1.1rem 1.3rem;
        margin-bottom: 0.9rem;
    }

    /* Alert Triage Cards */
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

    /* Tabs */
    [data-testid="stTabs"] [role="tab"] {
        font-family: 'Inter', sans-serif !important;
        color: #7E92B2 !important;
        font-weight: 600 !important;
        font-size: 0.84rem !important;
        padding: 0.6rem 1rem !important;
    }
    [data-testid="stTabs"] [role="tab"][aria-selected="true"] {
        color: #00A8FF !important;
        border-bottom-color: #0082F0 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

render_top_nav()

ERICSSON_PLOTLY = dict(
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


cells = load_radio_cells()
alerts_df = load_all_alerts()
eval_summary = load_json_report(str(DEFAULT_REPORT_JSON))
public_lte_eval = load_json_report(str(PUBLIC_LTE_REPORT_JSON))

# ── Ericsson NOC Command Header ────────────────────────────────────────────────
best_row = eval_summary["results"][0] if eval_summary and eval_summary.get("results") else None
best_model_lbl = best_row["model"].upper() if best_row else "UNINITIALIZED"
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
          <div class="noc-kicker">RAN OPERATIONS INTELLIGENCE · 4G / 5G CELL TELEMETRY</div>
          <div class="noc-title">Radio Network KPI Anomaly Monitor</div>
          <div class="noc-subtitle">15-min ROP Ingestion · Unsupervised Fault Detection · Grounded Root-Cause Triage</div>
        </div>
      </div>
      <div class="noc-pills">
        <span class="noc-pill noc-pill-live">● ENGINE ONLINE · {escape_html_text(best_model_lbl)}</span>
        <span class="noc-pill noc-pill-sec">🔒 SSRF &amp; XSS GUARD · {escape_html_text(auth_state)}</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

if not cells or eval_summary is None:
    st.warning(
        "Radio Network KPI database or evaluation report has not been generated yet. "
        "Click below to run the offline evaluation pipeline (`python -m app.radio.evaluate`)."
    )
    if st.button("Initialize RAN Data & Run Detector Benchmark"):
        with st.spinner("Simulating 50 cells over 14 days, fitting 4 detectors, and scoring alerts..."):
            run_evaluation(log_mlflow=False, persist_db=True)
            st.cache_data.clear()
            st.rerun()
    st.stop()

# ── Top Telemetry KPI Strip ────────────────────────────────────────────────────
cause_eval = eval_summary.get("cause_eval_detected", {})
critical_cnt = int((alerts_df["severity"] == "Critical").sum()) if len(alerts_df) else 0
high_cnt = len(alerts_df) - critical_cnt

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(
        f"""
        <div class="noc-card">
          <div class="noc-card-accent" style="background:#0082F0;"></div>
          <div class="noc-card-label">Monitored Radio Cells</div>
          <div class="noc-card-val">{len(cells)}</div>
          <div class="noc-card-sub">{eval_summary['n_train'] + eval_summary['n_test']:,} ROP intervals (15-min)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        f"""
        <div class="noc-card">
          <div class="noc-card-accent" style="background:#FF3B5C;"></div>
          <div class="noc-card-label">Active Alerts Logged</div>
          <div class="noc-card-val">{len(alerts_df):,}</div>
          <div class="noc-card-sub"><span style="color:#FF3B5C;font-weight:600;">{critical_cnt:,} Critical</span> · {high_cnt:,} High</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c3:
    st.markdown(
        f"""
        <div class="noc-card">
          <div class="noc-card-accent" style="background:#00D084;"></div>
          <div class="noc-card-label">Top Detector ({escape_html_text(best_row['model'])})</div>
          <div class="noc-card-val">F1 {best_row['f1']:.3f}</div>
          <div class="noc-card-sub">PR-AUC {best_row['pr_auc']:.3f} · Recall {best_row['recall']*100:.1f}%</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c4:
    match_pct = cause_eval.get("cause_match_rate", 0.0) * 100.0
    exp_mode = cause_eval.get("mode", "template")
    st.markdown(
        f"""
        <div class="noc-card">
          <div class="noc-card-accent" style="background:#00C2FF;"></div>
          <div class="noc-card-label">Root-Cause Match Rate</div>
          <div class="noc-card-val">{match_pct:.1f}%</div>
          <div class="noc-card-sub">{cause_eval.get('matches', 0)}/{cause_eval.get('evaluated_alerts', 0)} TP alerts ({escape_html_text(exp_mode)})</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)

# ── Navigation Tabs ────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs(
    [
        "Cell Telemetry & Heatmap",
        "Alert Triage Cards",
        "Live ROP Stream & Public Data",
        "Model Benchmark & Security",
    ]
)

with tab1:
    default_cell_idx = 0
    if len(alerts_df) > 0:
        top_alert_cell = alerts_df["cell_id"].value_counts().index[0]
        if top_alert_cell in cells:
            default_cell_idx = cells.index(top_alert_cell)

    ctrl1, ctrl2, ctrl3 = st.columns([1.15, 1.45, 1.15])
    with ctrl1:
        selected_cell = st.selectbox("Target Radio Cell", cells, index=default_cell_idx)
    with ctrl2:
        selected_kpi = st.selectbox(
            "Primary KPI Trace",
            KPI_COLUMNS,
            index=KPI_COLUMNS.index("avg_sinr_db"),
            format_func=lambda k: KPI_LABELS.get(k, k),
        )
    with ctrl3:
        window_opt = st.radio(
            "Time Horizon",
            ["Test Split (Last 4 Days)", "Full 14 Days"],
            horizontal=True,
        )

    cell_df = load_cell_series(selected_cell)
    if window_opt == "Test Split (Last 4 Days)" and len(cell_df) > 0:
        cutoff = cell_df["timestamp"].max() - pd.Timedelta(days=4)
        view_df = cell_df[cell_df["timestamp"] >= cutoff].copy()
    else:
        view_df = cell_df.copy()

    cell_alerts = (
        alerts_df[
            (alerts_df["cell_id"] == selected_cell)
            & (alerts_df["timestamp"] >= view_df["timestamp"].min())
        ]
        if len(alerts_df) > 0 and len(view_df) > 0
        else pd.DataFrame()
    )

    fig_ts = go.Figure()
    fig_ts.add_trace(
        go.Scatter(
            x=view_df["timestamp"],
            y=view_df[selected_kpi],
            mode="lines",
            name=KPI_LABELS.get(selected_kpi, selected_kpi),
            line=dict(color="#0082F0", width=2.1),
            fill="tozeroy",
            fillcolor="rgba(0, 130, 240, 0.08)",
        )
    )

    if len(cell_alerts) > 0:
        merged_alerts = cell_alerts.merge(
            view_df[["timestamp", selected_kpi]],
            on="timestamp",
            how="inner",
        )
        for cause in [*ANOMALY_TYPES, "unusual_activity"]:
            sub = merged_alerts[merged_alerts["likely_cause"] == cause]
            if len(sub) == 0:
                continue
            fig_ts.add_trace(
                go.Scatter(
                    x=sub["timestamp"],
                    y=sub[selected_kpi],
                    mode="markers",
                    name=f"Fault: {cause.replace('_', ' ').title()}",
                    marker=dict(
                        color=CAUSE_COLORS.get(cause, "#FF3B5C"),
                        size=10,
                        symbol="diamond",
                        line=dict(color="#F8FAFC", width=1.1),
                    ),
                    customdata=sub[["anomaly_score", "explanation"]].to_numpy(),
                    hovertemplate=(
                        "<b>%{x|%Y-%m-%d %H:%M}</b><br>"
                        f"{KPI_LABELS.get(selected_kpi, selected_kpi)}: %{{y:.2f}}<br>"
                        "Score: %{customdata[0]:.3f}<br>"
                        "%{customdata[1]}<extra></extra>"
                    ),
                )
            )

    fig_ts.update_layout(
        **ERICSSON_PLOTLY,
        title=dict(
            text=f"<b>{selected_cell}</b> · {KPI_LABELS.get(selected_kpi, selected_kpi)}",
            font=dict(size=14, color="#E6EDF7"),
        ),
        hovermode="x unified",
        height=390,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, bgcolor="rgba(0,0,0,0)"),
    )
    st.plotly_chart(fig_ts, use_container_width=True)

    st.markdown('<div class="noc-section">CORRELATED SECTOR KPI SIGNATURES</div>', unsafe_allow_html=True)
    sub_specs = [
        ("prb_utilization_pct", "#00C2FF"),
        ("throughput_mbps", "#00D084"),
        ("drop_call_rate_pct", "#FFB020"),
        ("handover_success_pct", "#60B8FF"),
    ]
    kcols = st.columns(2)
    for idx, (kpi_col, trace_color) in enumerate(sub_specs):
        with kcols[idx % 2]:
            mini = go.Figure()
            mini.add_trace(
                go.Scatter(
                    x=view_df["timestamp"],
                    y=view_df[kpi_col],
                    mode="lines",
                    line=dict(color=trace_color, width=1.6),
                    name=KPI_LABELS[kpi_col],
                )
            )
            if len(cell_alerts) > 0:
                m_sub = cell_alerts.merge(view_df[["timestamp", kpi_col]], on="timestamp", how="inner")
                if len(m_sub) > 0:
                    mini.add_trace(
                        go.Scatter(
                            x=m_sub["timestamp"],
                            y=m_sub[kpi_col],
                            mode="markers",
                            marker=dict(color="#FF3B5C", size=7, symbol="x"),
                            name="Alert",
                        )
                    )
            mini.update_layout(
                **ERICSSON_PLOTLY,
                title=dict(text=KPI_LABELS[kpi_col], font=dict(size=12, color="#CBD5E1")),
                height=225,
                showlegend=False,
            )
            st.plotly_chart(mini, use_container_width=True)

    st.markdown('<div class="noc-section">NETWORK ALERT DENSITY MATRIX (CELL × HOUR OF DAY)</div>', unsafe_allow_html=True)
    if len(alerts_df) > 0:
        hm_df = alerts_df.copy()
        hm_df["hour"] = hm_df["timestamp"].dt.hour
        top_cells = hm_df["cell_id"].value_counts().head(22).index.tolist()
        pivot = (
            hm_df[hm_df["cell_id"].isin(top_cells)]
            .pivot_table(index="cell_id", columns="hour", values="id", aggfunc="count", fill_value=0)
            .reindex(index=sorted(top_cells), columns=list(range(24)), fill_value=0)
        )
        fig_hm = px.imshow(
            pivot,
            labels=dict(x="Hour of Day (UTC)", y="Radio Cell", color="Alerts"),
            color_continuous_scale=[[0.0, "#081224"], [0.3, "#004E98"], [0.65, "#00A8FF"], [0.85, "#FFB020"], [1.0, "#FF3B5C"]],
            aspect="auto",
        )
        fig_hm.update_layout(
            **ERICSSON_PLOTLY,
            title=dict(text="Alert Concentration Across Top 22 Active Cells", font=dict(size=13, color="#E6EDF7")),
            height=450,
        )
        st.plotly_chart(fig_hm, use_container_width=True)
    else:
        st.info("No alerts detected in the current test split.")

with tab2:
    st.markdown('<div class="noc-section">PLAIN-ENGLISH RAN INCIDENT TRIAGE FEED</div>', unsafe_allow_html=True)

    f1, f2, f3 = st.columns([1.2, 1.2, 1.0])
    with f1:
        filter_cell = st.selectbox("Filter by Cell", ["All Cells", *cells], key="exp_cell")
    with f2:
        filter_cause = st.selectbox("Filter by Likely Cause", ["All Causes", *ANOMALY_TYPES], key="exp_cause")
    with f3:
        max_cards = st.slider("Alert Cards Shown", min_value=5, max_value=50, value=15, step=5)

    filtered = alerts_df.copy()
    if filter_cell != "All Cells":
        filtered = filtered[filtered["cell_id"] == filter_cell]
    if filter_cause != "All Causes":
        filtered = filtered[filtered["likely_cause"] == filter_cause]

    st.caption(f"Displaying {min(len(filtered), max_cards)} of {len(filtered):,} matching alerts (newest first).")

    if len(filtered) == 0:
        st.success("All monitored cells nominal for the selected filters.")
    else:
        for _, row in filtered.head(max_cards).iterrows():
            cause_key = str(row["likely_cause"])
            cause_col = CAUSE_COLORS.get(cause_key, "#FF3B5C")
            cause_str = escape_html_text(cause_key.replace("_", " "))
            cell_esc = escape_html_text(row["cell_id"])
            exp_esc = escape_html_text(row["explanation"])
            chk_esc = escape_html_text(row["next_check"])
            src_esc = escape_html_text(row["explanation_source"])
            sev_esc = escape_html_text(row["severity"])
            ts_str = row["timestamp"].strftime("%Y-%m-%d %H:%M")

            kpi_chips = ""
            for k in (row["top_kpis"] or [])[:3]:
                k_name = escape_html_text(k.get("kpi", ""))
                k_val = escape_html_text(k.get("value", ""))
                z_val = float(k.get("z_score", 0.0))
                kpi_chips += f'<span class="noc-kpi-chip">{k_name}: {k_val} (z={z_val:+.1f})</span>'

            st.markdown(
                f"""
                <div class="noc-alert" style="border-left-color:{cause_col};">
                  <div class="noc-alert-head">
                    <div style="display:flex;align-items:center;gap:0.55rem;flex-wrap:wrap;">
                      <span class="noc-cell-tag">{cell_esc}</span>
                      <span class="noc-badge" style="background:{cause_col}22;color:{cause_col};border:1px solid {cause_col}66;">
                        {cause_str}
                      </span>
                      <span class="noc-badge" style="background:#13203A;color:#93A8C7;border:1px solid #22355A;">
                        {sev_esc} · Score {row['anomaly_score']:.3f}
                      </span>
                      <span style="font-family:'JetBrains Mono',monospace;font-size:0.68rem;color:#647A9C;">
                        via {src_esc}
                      </span>
                    </div>
                    <div style="font-family:'JetBrains Mono',monospace;font-size:0.72rem;color:#7E92B2;">
                      {ts_str} UTC
                    </div>
                  </div>
                  <div style="margin-top:0.5rem;font-size:0.86rem;color:#E6EDF7;line-height:1.45;">
                    {exp_esc}
                  </div>
                  <div>{kpi_chips}</div>
                  <div class="noc-action">
                    <strong style="color:#00A8FF;">NEXT CHECK:</strong> {chk_esc}
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

with tab3:
    st.markdown(
        '<div class="noc-section">LIVE 15-MIN ROP STREAM &amp; PUBLIC OPERATOR DATASET CONNECTOR</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="noc-panel">
          <div style="font-size:0.84rem;color:#E6EDF7;line-height:1.6;">
            <strong>Production Connection Flow:</strong>
            <code>ENM / Public CSV / Live ROP</code> ──► <code>POST /ingest/rop</code> ──►
            <code>ML Detector</code> ──► <code>SQLite / PostgreSQL + Alert Cards + HTTPS Webhook</code>
          </div>
          <div style="font-size:0.78rem;color:#8CA0BF;margin-top:0.35rem;">
            Supports canonical 7-KPI CSVs, the real public <strong>33-cell 4G LTE OSS dataset</strong>, and
            <strong>Ericsson Outlier Nexus (EON)</strong> files automatically.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    api_endpoint = st.text_input(
        "Target Ingestion API Endpoint",
        value="http://127.0.0.1:8000/ingest/rop",
        help="Calls the running FastAPI service; automatically falls back to in-process FastAPI if offline.",
    )

    def _post_rop_payload(payload: dict) -> tuple[dict, str]:
        headers = {}
        api_key = os.getenv("RADIO_API_KEY", "").strip()
        if api_key:
            headers["X-API-Key"] = api_key
        try:
            resp = httpx.post(api_endpoint, json=payload, headers=headers, timeout=15.0)
            resp.raise_for_status()
            return resp.json(), f"Live HTTP ({api_endpoint})"
        except Exception:
            from fastapi.testclient import TestClient

            from app.radio.api import app as radio_fastapi_app

            resp = TestClient(radio_fastapi_app).post("/ingest/rop", json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json(), "In-process FastAPI"

    col_sim, col_csv = st.columns(2)

    with col_sim:
        st.markdown("#### 1. Emit Live 15-Min ROP Batch")
        sim_cell = st.selectbox("Target Radio Cell", cells, index=min(11, len(cells) - 1), key="rop_cell")
        sim_scenario = st.selectbox(
            "Tower Fault Scenario",
            ["normal", "interference", "congestion", "outage", "handover_failure"],
            format_func=lambda s: {
                "normal": "Nominal Operation (Healthy)",
                "interference": "RF Interference (SINR drop + DCR spike)",
                "congestion": "Traffic Congestion (PRB > 96% + Throughput drop)",
                "outage": "Cell Outage (Sleeping Cell / Traffic near zero)",
                "handover_failure": "Mobility Fault (Handover Success drop)",
            }[s],
            key="rop_scenario",
        )
        batch_scope = st.radio(
            "Batch Scope",
            ["All 50 Cells (Full Network ROP)", "Selected Cell Only (1 Row)"],
            horizontal=True,
            key="rop_scope",
        )
        webhook_input = st.text_input(
            "Optional Alert Webhook URL (HTTPS only; private IPs blocked)",
            value="",
            placeholder="https://hooks.slack.com/services/...",
            key="rop_webhook",
        )

        if st.button("Emit 15-Min ROP Batch to API", use_container_width=True):
            if "rop_clock" not in st.session_state:
                last_ts = alerts_df["timestamp"].max() if len(alerts_df) else datetime(2026, 3, 16, 0, 0)
                st.session_state["rop_clock"] = pd.to_datetime(last_ts).to_pydatetime() + timedelta(minutes=15)

            feeder_src = SimulatedROPSource(
                n_cells=len(cells),
                start_timestamp=st.session_state["rop_clock"],
                fault_probability=0.0,
                seed=int(st.session_state["rop_clock"].timestamp()) % 10000,
            )
            overrides = {} if sim_scenario == "normal" else {sim_cell: sim_scenario}
            subset = None if "50" in batch_scope else [sim_cell]
            rows = feeder_src.next_batch(fault_overrides=overrides, cell_subset=subset)
            st.session_state["rop_clock"] = feeder_src.current_ts

            payload = {
                "source": "live_noc_rop",
                "rows": rows,
                "persist": True,
                "use_llm": False,
                "webhook_url": webhook_input.strip() or None,
            }
            try:
                with st.spinner("Sending 15-min ROP batch to /ingest/rop..."):
                    result, transport = _post_rop_payload(payload)
                    st.session_state["last_rop_result"] = (result, transport)
                    st.cache_data.clear()
            except Exception as exc:
                st.error(f"Ingestion rejected: {exc}")

    with col_csv:
        st.markdown("#### 2. Stream Your Own CSV or Public 4G LTE Data")
        sample_df = pd.DataFrame(
            [
                {
                    "timestamp": "2026-03-16T19:00:00",
                    "cell_id": "CELL_012",
                    "traffic_gb": 3.40,
                    "active_users": 102.0,
                    "prb_utilization_pct": 51.5,
                    "drop_call_rate_pct": 0.65,
                    "handover_success_pct": 98.9,
                    "avg_sinr_db": 15.1,
                    "throughput_mbps": 44.0,
                },
                {
                    "timestamp": "2026-03-16T19:15:00",
                    "cell_id": "CELL_012",
                    "traffic_gb": 2.95,
                    "active_users": 104.0,
                    "prb_utilization_pct": 53.0,
                    "drop_call_rate_pct": 5.20,
                    "handover_success_pct": 98.0,
                    "avg_sinr_db": 4.9,
                    "throughput_mbps": 22.5,
                },
            ]
        )
        b_col1, b_col2 = st.columns(2)
        with b_col1:
            st.download_button(
                "Download Sample CSV Template",
                data=sample_df.to_csv(index=False).encode("utf-8"),
                file_name="sample_rop_batch.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with b_col2:
            if PUBLIC_LTE_CSV.exists():
                if st.button("Stream 1 ROP from Public 4G LTE Data", use_container_width=True):
                    pub_df, fmt_name = load_public_or_canonical_csv(PUBLIC_LTE_CSV)
                    first_ts = sorted(pub_df["timestamp"].unique())[10]
                    slice_df = pub_df[pub_df["timestamp"] == first_ts].head(33)
                    csv_rows = [
                        {
                            "timestamp": pd.to_datetime(r["timestamp"]).isoformat(),
                            "cell_id": str(r["cell_id"]),
                            **{k: float(r[k]) for k in KPI_COLUMNS},
                        }
                        for _, r in slice_df.iterrows()
                    ]
                    payload = {
                        "source": fmt_name,
                        "rows": csv_rows,
                        "persist": False,
                        "use_llm": False,
                    }
                    with st.spinner("Scoring real 33-cell 4G LTE OSS ROP batch..."):
                        result, transport = _post_rop_payload(payload)
                        st.session_state["last_rop_result"] = (result, transport)

        uploaded_csv = st.file_uploader(
            "Upload CSV (Canonical 7-KPI, Public 4G LTE 33-Cell OSS, or Ericsson EON)",
            type=["csv"],
            key="rop_csv_upload",
        )
        if uploaded_csv is not None:
            raw_bytes = uploaded_csv.getvalue()
            if len(raw_bytes) > MAX_CSV_UPLOAD_BYTES:
                st.error("Uploaded file exceeds the 25 MB safety limit.")
            else:
                tmp_csv = Path("/tmp") / f"ran_upload_{os.getpid()}.csv"
                tmp_csv.write_bytes(raw_bytes)
                try:
                    up_df, detected_fmt = load_public_or_canonical_csv(tmp_csv)
                    st.success(
                        f"Auto-detected `{detected_fmt}`: {len(up_df):,} rows across {up_df['cell_id'].nunique()} cell(s)."
                    )
                    st.dataframe(up_df.head(5), use_container_width=True, hide_index=True)
                    if st.button("Ingest & Score Uploaded CSV via /ingest/rop", use_container_width=True):
                        batch_df = up_df.head(500)
                        csv_rows = [
                            {
                                "timestamp": pd.to_datetime(r["timestamp"]).isoformat(),
                                "cell_id": str(r["cell_id"]),
                                **{k: float(r[k]) for k in KPI_COLUMNS},
                            }
                            for _, r in batch_df.iterrows()
                        ]
                        payload = {
                            "source": f"{detected_fmt}:{uploaded_csv.name}",
                            "rows": csv_rows,
                            "persist": True,
                            "use_llm": False,
                        }
                        with st.spinner("Ingesting and scoring uploaded CSV..."):
                            result, transport = _post_rop_payload(payload)
                            st.session_state["last_rop_result"] = (result, transport)
                            st.cache_data.clear()
                except Exception as exc:
                    st.error(f"Could not parse uploaded CSV: {exc}")
                finally:
                    if tmp_csv.exists():
                        tmp_csv.unlink()

    if "last_rop_result" in st.session_state:
        res, transport = st.session_state["last_rop_result"]
        st.markdown(
            f'<div class="noc-section">INGESTION RESPONSE · {escape_html_text(res["rop_id"])} ({escape_html_text(transport)})</div>',
            unsafe_allow_html=True,
        )
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Rows Ingested", res["received_rows"])
        m2.metric("Alerts Triggered", res["anomalies_detected"])
        m3.metric("End-to-End Latency", f"{res['latency_ms']:.1f} ms")
        m4.metric("Detector Model", res["model_name"])

        flagged = [r for r in res["results"] if r["is_anomaly"]]
        if flagged:
            for item in flagged[:10]:
                col = CAUSE_COLORS.get(item["likely_cause"], "#FF3B5C")
                st.markdown(
                    f"""
                    <div class="noc-alert" style="border-left-color:{col};">
                      <div class="noc-alert-head">
                        <div style="display:flex;align-items:center;gap:0.55rem;">
                          <span class="noc-cell-tag">{escape_html_text(item['cell_id'])}</span>
                          <span class="noc-badge" style="background:{col}22;color:{col};border:1px solid {col}66;">
                            {escape_html_text(str(item['likely_cause']).replace('_', ' '))}
                          </span>
                          <span class="noc-badge" style="background:#13203A;color:#93A8C7;border:1px solid #22355A;">
                            Score {item['anomaly_score']:.3f} / thr {item['threshold']:.3f}
                          </span>
                        </div>
                        <div style="font-family:'JetBrains Mono',monospace;font-size:0.72rem;color:#7E92B2;">
                          {escape_html_text(item['timestamp'])}
                        </div>
                      </div>
                      <div style="margin-top:0.45rem;font-size:0.85rem;color:#E6EDF7;">
                        {escape_html_text(item['explanation'])}
                      </div>
                      <div class="noc-action">
                        <strong style="color:#00A8FF;">NEXT CHECK:</strong> {escape_html_text(item['next_check'])}
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.success("All cells in this ROP batch scored NOMINAL — zero anomalies detected.")

with tab4:
    st.markdown('<div class="noc-section">PRIMARY BENCHMARK · 50 SIMULATED CELLS (2.0% LABELLED FAULTS)</div>', unsafe_allow_html=True)
    st.info(
        f"**Dataset**: `{eval_summary['dataset_source']}` — "
        f"{eval_summary['n_train']:,} train rows (Days 1–10) / "
        f"{eval_summary['n_test']:,} test rows (Days 11–14; {eval_summary['n_test_anomalies']:,} injected labelled anomalies). "
        "All scalers and thresholds are fitted strictly on training data with zero test leakage."
    )

    res_rows = eval_summary.get("results", [])
    comp_df = pd.DataFrame(
        [
            {
                "Model": r["model"],
                "Precision": round(r["precision"], 4),
                "Recall": round(r["recall"], 4),
                "F1": round(r["f1"], 4),
                "PR-AUC": round(r["pr_auc"], 4),
                "ROC-AUC": round(r["roc_auc"], 4),
                "Fit (s)": round(r["fit_time_sec"], 2),
                "Outage Rec": round(r["per_type_recall"].get("outage", 0.0), 4),
                "Congestion Rec": round(r["per_type_recall"].get("congestion", 0.0), 4),
                "Interference Rec": round(r["per_type_recall"].get("interference", 0.0), 4),
                "HO Fail Rec": round(r["per_type_recall"].get("handover_failure", 0.0), 4),
            }
            for r in res_rows
        ]
    )
    st.dataframe(comp_df, use_container_width=True, hide_index=True)

    recall_long = []
    for r in res_rows:
        for atype in ANOMALY_TYPES:
            recall_long.append(
                {
                    "Model": r["model"],
                    "Anomaly Type": atype.replace("_", " ").title(),
                    "Recall": r["per_type_recall"].get(atype, 0.0),
                }
            )
    fig_rec = px.bar(
        pd.DataFrame(recall_long),
        x="Anomaly Type",
        y="Recall",
        color="Model",
        barmode="group",
        color_discrete_sequence=["#0082F0", "#00D084", "#FFB020", "#A855F7"],
    )
    fig_rec.update_layout(
        **ERICSSON_PLOTLY,
        title=dict(text="Recall by Fault Class Across Unsupervised Detectors", font=dict(size=13, color="#E6EDF7")),
        height=340,
    )
    fig_rec.update_yaxes(range=[0, 1.05])
    st.plotly_chart(fig_rec, use_container_width=True)

    if public_lte_eval:
        st.markdown(
            '<div class="noc-section">REAL PUBLIC OPERATOR VALIDATION · 33 COMMERCIAL 4G LTE CELLS (36,904 ROWS)</div>',
            unsafe_allow_html=True,
        )
        st.warning(
            "**Honest Real-Data Finding**: On the real public 33-cell 4G LTE OSS dataset "
            f"(`{public_lte_eval['n_train'] + public_lte_eval['n_test']:,}` rows), the operator's `Unusual` label occurs in "
            "**27.5%** of all intervals (frequent regime shifts rather than rare ~2% tail faults). "
            "Consequently, purely unsupervised outlier detectors achieve lower PR-AUC (~0.27–0.29) than on rare 2% faults "
            "(PR-AUC 0.973), illustrating why high-prevalence operational labels require supervised classifiers in production."
        )
        pub_df_tbl = pd.DataFrame(
            [
                {
                    "Model": r["model"],
                    "Precision": round(r["precision"], 4),
                    "Recall": round(r["recall"], 4),
                    "F1": round(r["f1"], 4),
                    "PR-AUC": round(r["pr_auc"], 4),
                    "ROC-AUC": round(r["roc_auc"], 4),
                }
                for r in public_lte_eval.get("results", [])
            ]
        )
        st.dataframe(pub_df_tbl, use_container_width=True, hide_index=True)

    st.markdown('<div class="noc-section">SECURITY HARDENING &amp; PRODUCTION POSTURE</div>', unsafe_allow_html=True)
    st.markdown(
        """
        <div class="noc-panel">
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:0.85rem;font-size:0.8rem;color:#CBD5E1;">
            <div><strong style="color:#00A8FF;">API Authentication</strong><br>Constant-time <code>X-API-Key</code> verification via <code>RADIO_API_KEY</code> env var (401 on invalid/missing key in prod).</div>
            <div><strong style="color:#00A8FF;">SSRF Webhook Protection</strong><br><code>webhook_url</code> enforces HTTPS-only and blocks localhost, RFC1918 private IPs, and cloud metadata (<code>169.254.169.254</code>).</div>
            <div><strong style="color:#00A8FF;">XSS &amp; Injection Defense</strong><br>All dynamic UI fields are HTML-escaped; <code>cell_id</code> validated via strict regex; SQLAlchemy parameterized ORM prevents SQLi.</div>
            <div><strong style="color:#00A8FF;">DoS &amp; Header Hardening</strong><br>Batch size capped (5,000 rows), CSV upload capped (25 MB), plus <code>X-Frame-Options: DENY</code> &amp; <code>nosniff</code> headers.</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
