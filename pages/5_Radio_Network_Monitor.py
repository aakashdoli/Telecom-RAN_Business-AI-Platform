"""Screen 1 of the Radio Suite: Cell KPI Telemetry & Network Alert Heatmap."""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app.radio.security import escape_html_text
from app.radio.simulate import ANOMALY_TYPES, KPI_COLUMNS
from app.radio.ui_theme import (
    CAUSE_COLORS,
    KPI_LABELS,
    NOC_PLOTLY,
    ensure_radio_data_ready,
    load_cell_series,
    render_radio_shell,
)

st.set_page_config(
    page_title="Cell Telemetry · Radio Network Monitor",
    layout="wide",
    initial_sidebar_state="collapsed",
)

cells, alerts_df, eval_summary = ensure_radio_data_ready()
best_row = eval_summary["results"][0] if eval_summary.get("results") else None
best_model_name = best_row["model"] if best_row else "lof_novelty"

render_radio_shell(
    active_key="telemetry",
    title="Cell Telemetry & Signal Health",
    subtitle="Inspect 15-minute cell KPI traces, correlated RF fault signatures, and network-wide alert hotspots.",
    best_model_lbl=best_model_name,
)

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
          <div class="noc-card-label">Top Detector ({best_model_name})</div>
          <div class="noc-card-val">F1 {best_row['f1']:.3f}</div>
          <div class="noc-card-sub">PR-AUC {best_row['pr_auc']:.3f} · Recall {best_row['recall']*100:.1f}%</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with c4:
    explainer_mode = str(cause_eval.get("mode", "template"))
    if explainer_mode == "template":
        exp_val = "Template"
        exp_sub = "Offline grounded KPI rules · LLM optional"
    else:
        exp_val = escape_html_text(explainer_mode.upper())
        exp_sub = "Live LLM grounded alert explainer"
    st.markdown(
        f"""
        <div class="noc-card">
          <div class="noc-card-accent" style="background:#00C2FF;"></div>
          <div class="noc-card-label">Alert Explainer Mode</div>
          <div class="noc-card-val">{exp_val}</div>
          <div class="noc-card-sub">{exp_sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ── Cell Selector & Primary KPI Chart ──────────────────────────────────────────
st.markdown('<div class="noc-section">SECTOR KPI TIME-SERIES INSPECTOR</div>', unsafe_allow_html=True)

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
    **NOC_PLOTLY,
    title=dict(
        text=f"<b>{selected_cell}</b> · {KPI_LABELS.get(selected_kpi, selected_kpi)}",
        font=dict(size=14, color="#E6EDF7"),
    ),
    hovermode="x unified",
    height=390,
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, bgcolor="rgba(0,0,0,0)"),
)
st.plotly_chart(fig_ts, use_container_width=True)

# ── Correlated Sector Signatures ───────────────────────────────────────────────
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
            **NOC_PLOTLY,
            title=dict(text=KPI_LABELS[kpi_col], font=dict(size=12, color="#CBD5E1")),
            height=225,
            showlegend=False,
        )
        st.plotly_chart(mini, use_container_width=True)

# ── Network-Wide Alert Density Heatmap ─────────────────────────────────────────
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
        color_continuous_scale=[
            [0.0, "#081224"],
            [0.3, "#004E98"],
            [0.65, "#00A8FF"],
            [0.85, "#FFB020"],
            [1.0, "#FF3B5C"],
        ],
        aspect="auto",
    )
    fig_hm.update_layout(
        **NOC_PLOTLY,
        title=dict(text="Alert Concentration Across Top 22 Active Cells", font=dict(size=13, color="#E6EDF7")),
        height=440,
    )
    st.plotly_chart(fig_hm, use_container_width=True)
else:
    st.info("No alerts detected in the current test split.")
