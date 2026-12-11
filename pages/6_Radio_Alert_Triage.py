"""Screen 2 of the Radio Suite: Plain-English RAN Incident Triage & Root-Cause Queue."""

import pandas as pd
import plotly.express as px
import streamlit as st

from app.radio.security import escape_html_text
from app.radio.simulate import ANOMALY_TYPES
from app.radio.ui_theme import (
    CAUSE_COLORS,
    ERICSSON_PLOTLY,
    ensure_radio_data_ready,
    render_radio_shell,
)

st.set_page_config(
    page_title="Alert Triage · Radio Network Monitor",
    page_icon="🚨",
    layout="wide",
    initial_sidebar_state="collapsed",
)

cells, alerts_df, eval_summary = ensure_radio_data_ready()
best_row = eval_summary["results"][0] if eval_summary.get("results") else None
best_model_name = best_row["model"] if best_row else "lof_novelty"

render_radio_shell(
    active_key="triage",
    title="Incident Triage & Root-Cause Explanations",
    subtitle="Plain-English operational diagnostics, KPI deviation fingerprints, and recommended engineer checks.",
    best_model_lbl=best_model_name,
)

# ── Fault Class Breakdown KPI Cards ────────────────────────────────────────────
cause_counts = (
    alerts_df["likely_cause"].value_counts().to_dict() if len(alerts_df) else {}
)
cause_meta = [
    ("outage", "Cell Outages", "Traffic near zero / sleeping cell"),
    ("congestion", "Traffic Congestion", "PRB > 95% & throughput degradation"),
    ("interference", "RF Interference", "SINR crash & drop call spike"),
    ("handover_failure", "Handover Failures", "Mobility / neighbor drop"),
]

cols = st.columns(4)
for col, (key, label, desc) in zip(cols, cause_meta):
    accent = CAUSE_COLORS[key]
    cnt = int(cause_counts.get(key, 0))
    with col:
        st.markdown(
            f"""
            <div class="noc-card">
              <div class="noc-card-accent" style="background:{accent};"></div>
              <div class="noc-card-label">{label}</div>
              <div class="noc-card-val">{cnt:,}</div>
              <div class="noc-card-sub">{desc}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

# ── Distribution Chart ─────────────────────────────────────────────────────────
if len(alerts_df) > 0:
    st.markdown('<div class="noc-section">FAULT DISTRIBUTION BY ROOT CAUSE &amp; SEVERITY</div>', unsafe_allow_html=True)
    dist = alerts_df.groupby(["likely_cause", "severity"]).size().reset_index(name="Count")
    dist["Fault Class"] = dist["likely_cause"].str.replace("_", " ").str.title()
    fig_dist = px.bar(
        dist,
        x="Fault Class",
        y="Count",
        color="severity",
        barmode="group",
        color_discrete_map={"Critical": "#FF3B5C", "High": "#FFB020"},
    )
    fig_dist.update_layout(
        **ERICSSON_PLOTLY,
        title=dict(text="Detected Incidents by Classified Root Cause", font=dict(size=13, color="#E6EDF7")),
        height=270,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, bgcolor="rgba(0,0,0,0)"),
    )
    st.plotly_chart(fig_dist, use_container_width=True)

# ── Filters & Plain-English Triage Feed ────────────────────────────────────────
st.markdown('<div class="noc-section">OPERATOR INCIDENT TRIAGE QUEUE</div>', unsafe_allow_html=True)

f1, f2, f3, f4 = st.columns([1.15, 1.15, 0.95, 0.95])
with f1:
    filter_cell = st.selectbox("Radio Cell", ["All Cells", *cells], key="triage_cell")
with f2:
    filter_cause = st.selectbox("Likely Cause", ["All Causes", *ANOMALY_TYPES], key="triage_cause")
with f3:
    sort_by = st.selectbox("Sort Order", ["Newest First", "Highest Anomaly Score"], key="triage_sort")
with f4:
    max_cards = st.slider("Cards Shown", min_value=5, max_value=50, value=15, step=5)

filtered = alerts_df.copy()
if filter_cell != "All Cells":
    filtered = filtered[filtered["cell_id"] == filter_cell]
if filter_cause != "All Causes":
    filtered = filtered[filtered["likely_cause"] == filter_cause]
if sort_by == "Highest Anomaly Score" and len(filtered) > 0:
    filtered = filtered.sort_values("anomaly_score", ascending=False)

st.caption(f"Showing {min(len(filtered), max_cards)} of {len(filtered):,} matching incidents.")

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
        ts_str = pd.to_datetime(row["timestamp"]).strftime("%Y-%m-%d %H:%M")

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
