"""Screen 4 of the Radio Suite: ML Detector Benchmarks, Public Data Validation & Security Posture."""

import pandas as pd
import plotly.express as px
import streamlit as st

from app.radio.simulate import ANOMALY_TYPES
from app.radio.ui_theme import (
    ERICSSON_PLOTLY,
    PUBLIC_LTE_REPORT_JSON,
    ensure_radio_data_ready,
    load_json_report,
    render_radio_shell,
)

st.set_page_config(
    page_title="ML Benchmark & Security · Radio Network Monitor",
    page_icon="🏆",
    layout="wide",
    initial_sidebar_state="collapsed",
)

_, _, eval_summary = ensure_radio_data_ready()
public_lte_eval = load_json_report(str(PUBLIC_LTE_REPORT_JSON))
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

# ── Security Hardening & MLOps Reference ───────────────────────────────────────
st.markdown('<div class="noc-section">3. SECURITY CONTROLS &amp; MLOPS OPERATIONS</div>', unsafe_allow_html=True)
st.markdown(
    """
    <div class="noc-panel">
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:0.9rem;font-size:0.8rem;color:#CBD5E1;">
        <div><strong style="color:#00A8FF;">API Authentication</strong><br>Constant-time <code>X-API-Key</code> verification via <code>RADIO_API_KEY</code> env var (401 on invalid/missing key in prod).</div>
        <div><strong style="color:#00A8FF;">SSRF Webhook Protection</strong><br><code>webhook_url</code> enforces HTTPS-only and blocks localhost, RFC1918 private IPs, and cloud metadata (<code>169.254.169.254</code>).</div>
        <div><strong style="color:#00A8FF;">XSS &amp; Injection Defense</strong><br>All dynamic UI fields are HTML-escaped; <code>cell_id</code> validated via strict regex; SQLAlchemy parameterized ORM prevents SQLi.</div>
        <div><strong style="color:#00A8FF;">DoS &amp; Header Hardening</strong><br>Batch size capped (5,000 rows), CSV upload capped (25 MB), plus <code>X-Frame-Options: DENY</code> &amp; <code>nosniff</code> headers.</div>
      </div>
    </div>
    <div class="noc-panel">
      <div style="font-family:'JetBrains Mono',monospace;font-size:0.7rem;color:#00A8FF;font-weight:700;letter-spacing:.1em;margin-bottom:0.45rem;">
        MLOPS QUICK COMMANDS
      </div>
      <div style="font-size:0.8rem;color:#CBD5E1;line-height:1.8;">
        • <strong>Re-run full benchmark + MLflow logging:</strong> <code>python -m app.radio.evaluate</code><br>
        • <strong>Inspect MLflow runs &amp; confusion matrices:</strong> <code>mlflow ui</code><br>
        • <strong>Run FastAPI real-time scoring &amp; ingestion API:</strong> <code>uvicorn app.radio.api:app --reload</code>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)
