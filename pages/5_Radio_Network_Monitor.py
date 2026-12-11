import io
import json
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
from app.radio.simulate import ANOMALY_TYPES, KPI_COLUMNS, REQUIRED_COLUMNS
from app.utils.navigation import render_top_nav
from app.utils.styles import apply_custom_styles

st.set_page_config(
    page_title="Radio Network KPI Monitor",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="collapsed",
)
apply_custom_styles()
render_top_nav()

PLOTLY_DARK = dict(
    template="plotly_dark",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter", color="#94A3B8"),
    margin=dict(l=12, r=12, t=38, b=12),
)

KPI_LABELS = {
    "traffic_gb": "Traffic Volume (GB / 15m)",
    "active_users": "Active RRC Users",
    "prb_utilization_pct": "PRB Utilization (%)",
    "drop_call_rate_pct": "Drop Call Rate (%)",
    "handover_success_pct": "Handover Success (%)",
    "avg_sinr_db": "Average SINR (dB)",
    "throughput_mbps": "User Throughput (Mbps)",
}

CAUSE_COLORS = {
    "outage": "#EF4444",
    "congestion": "#F59E0B",
    "interference": "#A855F7",
    "handover_failure": "#38BDF8",
}


@st.cache_data(ttl=120)
def load_eval_summary(path_str: str) -> dict | None:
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
        rows = db.query(RadioAlert).order_by(RadioAlert.timestamp.desc()).all()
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


# ── Header ─────────────────────────────────────────────────────────────────────
st.markdown("# 📡 Radio Network KPI Monitor")
st.markdown(
    '<div style="font-size:.88rem;color:#64748B;margin-bottom:1.25rem;">'
    "4G/5G RAN cell anomaly detection · Unsupervised ML benchmark · Plain-English root-cause triage"
    "</div>",
    unsafe_allow_html=True,
)

cells = load_radio_cells()
alerts_df = load_all_alerts()
eval_summary = load_eval_summary(str(DEFAULT_REPORT_JSON))

if not cells or eval_summary is None:
    st.warning(
        "Radio Network KPI database or evaluation report has not been generated yet. "
        "Click below to run the offline evaluation pipeline (`python -m app.radio.evaluate`)."
    )
    if st.button("🚀 Generate Simulated RAN Data & Run Detector Benchmark"):
        with st.spinner("Simulating 50 cells over 14 days, fitting 4 detectors, and scoring alerts..."):
            run_evaluation(log_mlflow=False, persist_db=True)
            st.cache_data.clear()
            st.rerun()
    st.stop()

# ── Top KPI Summary Cards ──────────────────────────────────────────────────────
best_row = eval_summary["results"][0] if eval_summary.get("results") else None
cause_eval = eval_summary.get("cause_eval_detected", {})
critical_cnt = int((alerts_df["severity"] == "Critical").sum()) if len(alerts_df) else 0

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(
        f"""
        <div class="kpi-card">
          <div class="kpi-label">📡 Monitored Radio Cells</div>
          <div class="kpi-value">{len(cells)}</div>
          <div class="kpi-delta-neutral">{eval_summary['n_train'] + eval_summary['n_test']:,} intervals (15-min)</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c2:
    st.markdown(
        f"""
        <div class="kpi-card">
          <div class="kpi-label">🚨 Test Split Alerts</div>
          <div class="kpi-value">{len(alerts_df):,}</div>
          <div class="kpi-delta-negative">{critical_cnt:,} Critical · {len(alerts_df) - critical_cnt:,} High</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c3:
    best_f1 = best_row["f1"] if best_row else 0.0
    best_pr = best_row["pr_auc"] if best_row else 0.0
    best_name = best_row["model"] if best_row else "N/A"
    st.markdown(
        f"""
        <div class="kpi-card">
          <div class="kpi-label">🏆 Best Detector ({best_name})</div>
          <div class="kpi-value">F1 {best_f1:.3f}</div>
          <div class="kpi-delta-positive">PR-AUC {best_pr:.3f} · Recall {best_row['recall']:.3f}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c4:
    match_rate = cause_eval.get("cause_match_rate", 0.0) * 100.0
    exp_mode = cause_eval.get("mode", "template")
    st.markdown(
        f"""
        <div class="kpi-card">
          <div class="kpi-label">🧠 Cause-Match Accuracy</div>
          <div class="kpi-value">{match_rate:.1f}%</div>
          <div class="kpi-delta-positive">Mode: {exp_mode} ({cause_eval.get('matches', 0)}/{cause_eval.get('evaluated_alerts', 0)})</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown("<br>", unsafe_allow_html=True)

# ── Tabs ───────────────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs(
    [
        "📈 Cell KPIs & Alert Heatmap",
        "🚨 Alert Explanations",
        "⚡ Live ROP Ingestion",
        "🏆 Detector Benchmark",
    ]
)

with tab1:
    # Default to a cell that has alerts so the user sees immediate signal
    default_cell_idx = 0
    if len(alerts_df) > 0:
        top_alert_cell = alerts_df["cell_id"].value_counts().index[0]
        if top_alert_cell in cells:
            default_cell_idx = cells.index(top_alert_cell)

    ctrl1, ctrl2, ctrl3 = st.columns([1.2, 1.4, 1.2])
    with ctrl1:
        selected_cell = st.selectbox("Select Radio Cell", cells, index=default_cell_idx)
    with ctrl2:
        selected_kpi = st.selectbox(
            "Primary KPI Time Series",
            KPI_COLUMNS,
            index=KPI_COLUMNS.index("avg_sinr_db"),
            format_func=lambda k: KPI_LABELS.get(k, k),
        )
    with ctrl3:
        window_opt = st.radio(
            "Window",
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

    # Primary KPI Time-Series Chart with Alert Markers
    fig_ts = go.Figure()
    fig_ts.add_trace(
        go.Scatter(
            x=view_df["timestamp"],
            y=view_df[selected_kpi],
            mode="lines",
            name=KPI_LABELS.get(selected_kpi, selected_kpi),
            line=dict(color="#818CF8", width=2),
        )
    )

    if len(cell_alerts) > 0:
        merged_alerts = cell_alerts.merge(
            view_df[["timestamp", selected_kpi]],
            on="timestamp",
            how="inner",
        )
        for cause in ANOMALY_TYPES:
            sub = merged_alerts[merged_alerts["likely_cause"] == cause]
            if len(sub) == 0:
                continue
            fig_ts.add_trace(
                go.Scatter(
                    x=sub["timestamp"],
                    y=sub[selected_kpi],
                    mode="markers",
                    name=f"Alert: {cause.replace('_', ' ')}",
                    marker=dict(
                        color=CAUSE_COLORS.get(cause, "#EF4444"),
                        size=10,
                        symbol="diamond",
                        line=dict(color="#F8FAFC", width=1),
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
        **PLOTLY_DARK,
        title=f"{selected_cell} — {KPI_LABELS.get(selected_kpi, selected_kpi)}",
        hovermode="x unified",
        height=390,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    st.plotly_chart(fig_ts, use_container_width=True)

    # Secondary 4-KPI Fault Signature Strip
    st.markdown('<div class="section-header">📊 CORRELATED RAN KPI SIGNATURES</div>', unsafe_allow_html=True)
    sub_kpis = ["prb_utilization_pct", "throughput_mbps", "drop_call_rate_pct", "handover_success_pct"]
    kcols = st.columns(2)
    for idx, kpi_col in enumerate(sub_kpis):
        with kcols[idx % 2]:
            mini = go.Figure()
            mini.add_trace(
                go.Scatter(
                    x=view_df["timestamp"],
                    y=view_df[kpi_col],
                    mode="lines",
                    line=dict(color="#38BDF8" if idx % 2 == 0 else "#10B981", width=1.6),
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
                            marker=dict(color="#EF4444", size=7, symbol="x"),
                            name="Alert",
                        )
                    )
            mini.update_layout(
                **PLOTLY_DARK,
                title=KPI_LABELS[kpi_col],
                height=220,
                showlegend=False,
            )
            st.plotly_chart(mini, use_container_width=True)

    # Alert Heatmap: Alerts per Cell per Hour of Day
    st.markdown('<div class="section-header">🔥 NETWORK ALERT HEATMAP (CELL × HOUR OF DAY)</div>', unsafe_allow_html=True)
    if len(alerts_df) > 0:
        hm_df = alerts_df.copy()
        hm_df["hour"] = hm_df["timestamp"].dt.hour
        top_cells = hm_df["cell_id"].value_counts().head(25).index.tolist()
        pivot = (
            hm_df[hm_df["cell_id"].isin(top_cells)]
            .pivot_table(index="cell_id", columns="hour", values="id", aggfunc="count", fill_value=0)
            .reindex(index=sorted(top_cells), columns=list(range(24)), fill_value=0)
        )
        fig_hm = px.imshow(
            pivot,
            labels=dict(x="Hour of Day (UTC)", y="Radio Cell", color="Alerts"),
            color_continuous_scale="YlOrRd",
            aspect="auto",
        )
        fig_hm.update_layout(
            **PLOTLY_DARK,
            title="Detected Alerts by Cell & Hour of Day (Top 25 Most Active Cells)",
            height=460,
        )
        st.plotly_chart(fig_hm, use_container_width=True)
    else:
        st.info("No alerts detected in the current test split.")

with tab2:
    st.markdown('<div class="section-header">🚨 PLAIN-ENGLISH RAN ALERT EXPLANATIONS</div>', unsafe_allow_html=True)

    f1, f2, f3 = st.columns([1.2, 1.2, 1.0])
    with f1:
        filter_cell = st.selectbox("Filter by Cell", ["All Cells", *cells], key="exp_cell")
    with f2:
        filter_cause = st.selectbox("Filter by Likely Cause", ["All Causes", *ANOMALY_TYPES], key="exp_cause")
    with f3:
        max_cards = st.slider("Max Alert Cards", min_value=5, max_value=50, value=15, step=5)

    filtered = alerts_df.copy()
    if filter_cell != "All Cells":
        filtered = filtered[filtered["cell_id"] == filter_cell]
    if filter_cause != "All Causes":
        filtered = filtered[filtered["likely_cause"] == filter_cause]

    st.caption(f"Showing {min(len(filtered), max_cards)} of {len(filtered):,} matching alerts (ordered newest first).")

    if len(filtered) == 0:
        st.success("No alerts match the selected filters.")
    else:
        for _, row in filtered.head(max_cards).iterrows():
            card_cls = "incident-critical" if row["severity"] == "Critical" else "incident-warning"
            cause_str = str(row["likely_cause"]).replace("_", " ").upper()
            cause_col = CAUSE_COLORS.get(row["likely_cause"], "#EF4444")

            kpi_pills = ""
            for k in (row["top_kpis"] or [])[:3]:
                z_val = k.get("z_score", 0.0)
                kpi_pills += (
                    f'<span style="display:inline-block;background:rgba(15,23,42,0.75);'
                    f'border:1px solid rgba(100,116,139,0.4);border-radius:6px;'
                    f'padding:2px 8px;margin-right:6px;font-size:0.72rem;color:#CBD5E1;">'
                    f'{k.get("kpi")}: {k.get("value")} (z={z_val:+.1f})</span>'
                )

            st.markdown(
                f"""
                <div class="{card_cls}">
                  <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;">
                    <div>
                      <strong style="color:#F8FAFC;font-size:0.9rem;">{row['cell_id']}</strong>
                      <span style="margin-left:0.6rem;padding:2px 8px;border-radius:999px;font-size:0.7rem;
                                   font-weight:700;background:{cause_col}22;color:{cause_col};border:1px solid {cause_col}66;">
                        {cause_str}
                      </span>
                      <span style="margin-left:0.5rem;font-size:0.74rem;color:#94A3B8;">
                        Score: {row['anomaly_score']:.3f} · Source: {row['explanation_source']}
                      </span>
                    </div>
                    <div class="incident-time">🕐 {row['timestamp'].strftime('%Y-%m-%d %H:%M')}</div>
                  </div>
                  <div class="incident-text" style="margin-top:0.55rem;font-size:0.86rem;color:#F1F5F9;">
                    {row['explanation']}
                  </div>
                  <div style="margin-top:0.45rem;">{kpi_pills}</div>
                  <div style="margin-top:0.45rem;font-size:0.76rem;color:#94A3B8;">
                    <strong>Next check:</strong> {row['next_check']}
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

with tab3:
    st.markdown(
        '<div class="section-header">⚡ LIVE 15-MIN ROP STREAM INGESTION (PLUG-AND-PLAY PROTOTYPE)</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        """
        <div class="glass-panel">
          <div style="font-size:0.84rem;color:#E2E8F0;line-height:1.6;">
            <strong>Real-World Connection Flow:</strong>
            <code>Your Data / ENM 15-min ROP</code> ──► <code>POST /ingest/rop</code> ──►
            <code>ML Anomaly Detector</code> ──► <code>SQLite / PostgreSQL + Alert Cards + Webhook</code>
          </div>
          <div style="font-size:0.78rem;color:#94A3B8;margin-top:0.35rem;">
            Send your own tower CSV data below or trigger a live 15-minute ROP batch right now—the exact same API
            endpoint accepts automated Ericsson ENM / Kafka / folder-drop streams with zero code changes.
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
        try:
            resp = httpx.post(api_endpoint, json=payload, timeout=15.0)
            resp.raise_for_status()
            return resp.json(), f"Live HTTP ({api_endpoint})"
        except Exception:
            from fastapi.testclient import TestClient

            from app.radio.api import app as radio_fastapi_app

            resp = TestClient(radio_fastapi_app).post("/ingest/rop", json=payload)
            resp.raise_for_status()
            return resp.json(), "In-process FastAPI fallback"

    col_sim, col_csv = st.columns(2)

    with col_sim:
        st.markdown("#### 1. Trigger a Live 15-Min ROP Batch")
        sim_cell = st.selectbox("Target Radio Cell", cells, index=min(11, len(cells) - 1), key="rop_cell")
        sim_scenario = st.selectbox(
            "Injected Tower Condition",
            ["normal", "interference", "congestion", "outage", "handover_failure"],
            format_func=lambda s: {
                "normal": "Normal Operation (Healthy)",
                "interference": "Radio Interference (SINR drop + Drop Call spike)",
                "congestion": "Traffic Congestion (PRB > 96% + Throughput drop)",
                "outage": "Cell Outage (Traffic near zero)",
                "handover_failure": "Handover Failure (Mobility drop)",
            }[s],
            key="rop_scenario",
        )
        batch_scope = st.radio(
            "Batch Size",
            ["All 50 Cells (Full Network ROP)", "Selected Cell Only (1 Row)"],
            horizontal=True,
            key="rop_scope",
        )
        webhook_input = st.text_input(
            "Optional Alert Webhook URL (Slack / Teams / ServiceNow)",
            value="",
            placeholder="https://hooks.slack.com/services/...",
            key="rop_webhook",
        )

        if st.button("📡 Emit 15-Min ROP Batch Now", use_container_width=True):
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
                "source": "live_dashboard_rop",
                "rows": rows,
                "persist": True,
                "use_llm": False,
                "webhook_url": webhook_input.strip() or None,
            }
            with st.spinner("Sending 15-min ROP batch to FastAPI /ingest/rop..."):
                result, transport = _post_rop_payload(payload)
                st.session_state["last_rop_result"] = (result, transport)
                st.cache_data.clear()

    with col_csv:
        st.markdown("#### 2. Stream Your Own Tower CSV Data")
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
        st.download_button(
            "⬇️ Download Sample ROP CSV Template",
            data=sample_df.to_csv(index=False).encode("utf-8"),
            file_name="sample_rop_batch.csv",
            mime="text/csv",
            use_container_width=True,
        )

        uploaded_csv = st.file_uploader(
            "Upload your CSV (must include timestamp, cell_id, and the 7 RAN KPIs)",
            type=["csv"],
            key="rop_csv_upload",
        )
        if uploaded_csv is not None:
            up_df = pd.read_csv(io.BytesIO(uploaded_csv.getvalue()))
            missing_cols = [c for c in REQUIRED_COLUMNS if c not in up_df.columns]
            if missing_cols:
                st.error(f"Uploaded CSV is missing required columns: {missing_cols}")
            else:
                st.success(f"Validated {len(up_df):,} rows across {up_df['cell_id'].nunique()} cell(s).")
                st.dataframe(up_df.head(5), use_container_width=True, hide_index=True)
                if st.button("🚀 Ingest & Score Uploaded CSV via /ingest/rop", use_container_width=True):
                    up_df["timestamp"] = pd.to_datetime(up_df["timestamp"])
                    csv_rows = [
                        {
                            "timestamp": r["timestamp"].isoformat(),
                            "cell_id": str(r["cell_id"]),
                            **{k: float(r[k]) for k in KPI_COLUMNS},
                        }
                        for _, r in up_df.iterrows()
                    ]
                    payload = {
                        "source": f"user_csv:{uploaded_csv.name}",
                        "rows": csv_rows,
                        "persist": True,
                        "use_llm": False,
                    }
                    with st.spinner("Ingesting and scoring your CSV via /ingest/rop..."):
                        result, transport = _post_rop_payload(payload)
                        st.session_state["last_rop_result"] = (result, transport)
                        st.cache_data.clear()

    if "last_rop_result" in st.session_state:
        res, transport = st.session_state["last_rop_result"]
        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(
            f'<div class="section-header">✅ LATEST INGESTION RESULT — {res["rop_id"]} ({transport})</div>',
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
                col = CAUSE_COLORS.get(item["likely_cause"], "#EF4444")
                st.markdown(
                    f"""
                    <div class="incident-critical">
                      <div style="display:flex;justify-content:space-between;align-items:center;">
                        <div>
                          <strong style="color:#F8FAFC;">{item['cell_id']}</strong>
                          <span style="margin-left:0.5rem;padding:2px 8px;border-radius:999px;font-size:0.7rem;
                                       font-weight:700;background:{col}22;color:{col};border:1px solid {col}66;">
                            {str(item['likely_cause']).replace('_', ' ').upper()}
                          </span>
                          <span style="margin-left:0.5rem;font-size:0.75rem;color:#94A3B8;">
                            Score {item['anomaly_score']:.3f} (threshold {item['threshold']:.3f})
                          </span>
                        </div>
                        <div class="incident-time">🕐 {item['timestamp']}</div>
                      </div>
                      <div class="incident-text" style="margin-top:0.45rem;color:#F1F5F9;">{item['explanation']}</div>
                      <div style="margin-top:0.35rem;font-size:0.76rem;color:#94A3B8;">
                        <strong>Next check:</strong> {item['next_check']}
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            st.success("All cells in this ROP batch scored NORMAL — zero anomalies detected.")

    st.markdown(
        """
        <div class="glass-panel" style="margin-top:1rem;">
          <div style="font-size:0.76rem;color:#818CF8;font-weight:700;text-transform:uppercase;letter-spacing:.08em;margin-bottom:0.45rem;">
            Automated Background Feeder CLI (Ericsson ENM Integration Pattern)
          </div>
          <div style="font-size:0.8rem;color:#CBD5E1;line-height:1.75;">
            • <strong>Continuous simulated ROP stream:</strong> <code>python -m app.radio.feeder --mode simulated --interval 5 --batches 10</code><br>
            • <strong>Watch a CSV drop folder (ENM export style):</strong> <code>python -m app.radio.feeder --mode watch --watch-dir data/rop_inbox</code><br>
            • <strong>Replay your own CSV one 15-min ROP at a time:</strong> <code>python -m app.radio.feeder --mode replay --csv path/to/my_data.csv</code>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with tab4:
    st.markdown('<div class="section-header">🏆 UNSUPERVISED DETECTOR BENCHMARK (4-DAY TEST SPLIT)</div>', unsafe_allow_html=True)

    st.info(
        f"**Dataset**: `{eval_summary['dataset_source']}` — "
        f"{eval_summary['n_train']:,} train rows (first 10 days) / "
        f"{eval_summary['n_test']:,} test rows (last 4 days; {eval_summary['n_test_anomalies']:,} injected labelled anomalies). "
        "All scalers and thresholds are fitted strictly on the training split with zero test leakage."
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

    # Per-anomaly-type recall grouped bar chart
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
        color_discrete_sequence=["#4F46E5", "#10B981", "#F59E0B", "#EC4899"],
    )
    fig_rec.update_layout(
        **PLOTLY_DARK,
        title="Recall by Radio Anomaly Type Across Detectors",
        yaxis=dict(range=[0, 1.05]),
        height=360,
    )
    st.plotly_chart(fig_rec, use_container_width=True)

    st.markdown(
        """
        <div class="glass-panel">
          <div style="font-size:0.78rem;color:#818CF8;font-weight:700;text-transform:uppercase;letter-spacing:.08em;margin-bottom:0.5rem;">
            MLOps & Serving Quick Reference
          </div>
          <div style="font-size:0.82rem;color:#CBD5E1;line-height:1.7;">
            • <strong>Re-run benchmark + MLflow logging:</strong> <code>python -m app.radio.evaluate</code><br>
            • <strong>Inspect MLflow runs & confusion matrices:</strong> <code>mlflow ui</code><br>
            • <strong>Start FastAPI scoring service:</strong> <code>uvicorn app.radio.api:app --reload</code>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
