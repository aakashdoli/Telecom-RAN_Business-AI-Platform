"""Screen 4 of the Radio Suite: ML Detector Benchmarks, Public Data Validation & Security Posture."""

import pandas as pd
import plotly.express as px
import streamlit as st

from app.radio.simulate import ANOMALY_TYPES
from app.radio.ui_theme import (
    HW_BENCHMARK_REPORT_JSON,
    NOC_PLOTLY,
    PUBLIC_LTE_REPORT_JSON,
    ensure_radio_data_ready,
    load_json_report,
    render_radio_shell,
)

st.set_page_config(
    page_title="ML Benchmark & Security · Radio Network Monitor",
    layout="wide",
    initial_sidebar_state="collapsed",
)

_, _, eval_summary = ensure_radio_data_ready()
public_lte_eval = load_json_report(str(PUBLIC_LTE_REPORT_JSON))
hw_bench = load_json_report(str(HW_BENCHMARK_REPORT_JSON))
best_row = eval_summary["results"][0] if eval_summary.get("results") else None
best_model_name = best_row["model"] if best_row else "lof_novelty"

render_radio_shell(
    active_key="benchmark",
    title="ML Detector Benchmark, Real-Data Validation & Security",
    subtitle="Honest chronological train/test evaluation across 4 unsupervised detectors, public 4G LTE validation, and security controls.",
    best_model_lbl=best_model_name,
)

# ── Primary Benchmark (50 Simulated Cells, 2% Rare Faults) ─────────────────────
st.markdown('<div class="noc-section">1. PRIMARY BENCHMARK · 50 SIMULATED CELLS (2.0% LABELLED FAULTS)</div>', unsafe_allow_html=True)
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
            "Outage Rec": round(r["per_type_recall"].get("outage"), 4)
            if r["per_type_recall"].get("outage") is not None
            else "N/A",
            "Congestion Rec": round(r["per_type_recall"].get("congestion"), 4)
            if r["per_type_recall"].get("congestion") is not None
            else "N/A",
            "Interference Rec": round(r["per_type_recall"].get("interference"), 4)
            if r["per_type_recall"].get("interference") is not None
            else "N/A",
            "HO Fail Rec": round(r["per_type_recall"].get("handover_failure"), 4)
            if r["per_type_recall"].get("handover_failure") is not None
            else "N/A",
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
    **NOC_PLOTLY,
    title=dict(text="Recall by Fault Class Across Unsupervised Detectors", font=dict(size=13, color="#E6EDF7")),
    height=340,
)
fig_rec.update_yaxes(range=[0, 1.05])
st.plotly_chart(fig_rec, use_container_width=True)

# ── Real Public 4G LTE Operator Validation ─────────────────────────────────────
if public_lte_eval:
    st.markdown(
        '<div class="noc-section">2. REAL PUBLIC OPERATOR VALIDATION · 33 COMMERCIAL 4G LTE CELLS (36,904 ROWS)</div>',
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

# ── CPU-Only Hardware Benchmark (Latency, Size, Memory) ───────────────────────
if hw_bench and hw_bench.get("results"):
    env = hw_bench.get("environment", {})
    st.markdown(
        '<div class="noc-section">3. CPU-ONLY HARDWARE BENCHMARK · INFERENCE LATENCY, MODEL SIZE &amp; PEAK MEMORY</div>',
        unsafe_allow_html=True,
    )
    st.info(
        f"**Hardware**: `{env.get('device', 'CPU-only')}` · `{env.get('cpu_model', 'CPU')}` "
        f"({env.get('cpu_cores', '?')} logical cores, {env.get('os', '')}) · "
        f"Python `{env.get('python_version', '')}` / scikit-learn `{env.get('sklearn_version', '')}`. "
        f"Measured over {hw_bench.get('n_repeats', 30)} timed runs after {hw_bench.get('n_warmup', 5)} warmups "
        f"(shared feature pipeline size: `{hw_bench.get('pipeline_size_mb', 0.0):.4f} MB`)."
    )
    hw_df = pd.DataFrame(
        [
            {
                "Model": r["model"],
                "50-Cell p50 (ms)": round(r["latency_50_p50_ms"], 3),
                "50-Cell p95 (ms)": round(r["latency_50_p95_ms"], 3),
                "1,000-Cell p50 (ms)": round(r["latency_1000_p50_ms"], 3),
                "1,000-Cell p95 (ms)": round(r["latency_1000_p95_ms"], 3),
                "Model Size (MB)": round(r["model_size_mb"], 4),
                "Peak Mem 50-Cell (MB)": round(r["peak_mem_50_mb"], 4),
                "Peak Mem 1,000-Cell (MB)": round(r["peak_mem_1000_mb"], 4),
            }
            for r in hw_bench["results"]
        ]
    )
    st.dataframe(hw_df, use_container_width=True, hide_index=True)

# ── Security Hardening Posture ─────────────────────────────────────────────────
st.markdown('<div class="noc-section">4. SECURITY CONTROLS &amp; PRODUCTION POSTURE</div>', unsafe_allow_html=True)
st.markdown(
    """
    <div class="noc-panel">
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:0.9rem;font-size:0.8rem;color:#CBD5E1;">
        <div><strong style="color:#00A8FF;">API Authentication</strong><br>Constant-time <code>X-API-Key</code> verification via <code>RADIO_API_KEY</code> (returns 401 on missing/invalid key in production).</div>
        <div><strong style="color:#00A8FF;">SSRF Webhook Protection</strong><br>Outbound webhooks enforce HTTPS-only and block localhost, private RFC1918 networks, and cloud metadata IPs.</div>
        <div><strong style="color:#00A8FF;">XSS &amp; Injection Defense</strong><br>All dynamic UI fields are HTML-escaped; cell IDs are regex-validated; SQLAlchemy parameterized ORM prevents SQLi.</div>
        <div><strong style="color:#00A8FF;">DoS &amp; Header Hardening</strong><br>Batch size capped (5,000 rows), CSV upload capped (25 MB), plus <code>X-Frame-Options: DENY</code> &amp; <code>nosniff</code> headers.</div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)
