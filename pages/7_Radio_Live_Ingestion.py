"""Screen 3 of the Radio Suite: Live 15-Minute ROP Stream & Public Operator Data Connector."""

import os
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pandas as pd
import streamlit as st

from app.radio.feeder import SimulatedROPSource
from app.radio.public_datasets import load_public_or_canonical_csv
from app.radio.security import MAX_CSV_UPLOAD_BYTES, escape_html_text
from app.radio.simulate import KPI_COLUMNS
from app.radio.ui_theme import (
    CAUSE_COLORS,
    PUBLIC_LTE_CSV,
    ensure_radio_data_ready,
    render_radio_shell,
)

st.set_page_config(
    page_title="Live ROP Stream · Radio Network Monitor",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

cells, alerts_df, eval_summary = ensure_radio_data_ready()
best_row = eval_summary["results"][0] if eval_summary.get("results") else None
best_model_name = best_row["model"] if best_row else "lof_novelty"

render_radio_shell(
    active_key="stream",
    title="Live 15-Minute ROP Ingestion & Data Connectors",
    subtitle="Stream real-time tower batches, upload custom or public 4G LTE CSVs, and test HTTPS alert webhooks.",
    best_model_lbl=best_model_name,
)

# ── Architecture Strip ─────────────────────────────────────────────────────────
st.markdown(
    """
    <div class="noc-panel">
      <div style="font-size:0.84rem;color:#E6EDF7;line-height:1.6;">
        <strong>Production Connection Flow:</strong>
        <code>ENM / Public CSV / Live ROP</code> ──► <code>POST /ingest/rop</code> ──►
        <code>ML Anomaly Detector</code> ──► <code>SQLite / PostgreSQL + Alert Cards + HTTPS Webhook</code>
      </div>
      <div style="font-size:0.78rem;color:#8CA0BF;margin-top:0.35rem;">
        Auto-detects canonical 7-KPI CSVs, the real public <strong>33-cell 4G LTE OSS dataset</strong>, and
        <strong>Ericsson Outlier Nexus (EON)</strong> tables with zero code changes.
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

api_endpoint = st.text_input(
    "Target Ingestion API Endpoint",
    value="http://127.0.0.1:8000/ingest/rop",
    help="Calls the live FastAPI service; automatically falls back to in-process FastAPI if unreachable.",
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
    st.markdown('<div class="noc-section">1. EMIT LIVE 15-MIN ROP BATCH</div>', unsafe_allow_html=True)
    sim_cell = st.selectbox("Target Radio Cell", cells, index=min(11, len(cells) - 1), key="rop_cell")
    sim_scenario = st.selectbox(
        "Tower Fault Condition",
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
        "Optional Alert Webhook URL (HTTPS only; private/metadata IPs blocked)",
        value="",
        placeholder="https://hooks.slack.com/services/...",
        key="rop_webhook",
    )

    if st.button("Emit 15-Min ROP Batch to API", type="primary", use_container_width=True):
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
    st.markdown('<div class="noc-section">2. STREAM CUSTOM OR PUBLIC 4G LTE CSV</div>', unsafe_allow_html=True)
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
    b1, b2 = st.columns(2)
    with b1:
        st.download_button(
            "Download Sample CSV Template",
            data=sample_df.to_csv(index=False).encode("utf-8"),
            file_name="sample_rop_batch.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with b2:
        if PUBLIC_LTE_CSV.exists():
            if st.button("Stream 1 ROP · Public 4G LTE Data", use_container_width=True):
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
                if st.button("Ingest & Score Uploaded CSV via /ingest/rop", type="primary", use_container_width=True):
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

# ── Live Ingestion Response ────────────────────────────────────────────────────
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

st.markdown(
    """
    <div class="noc-panel" style="margin-top:1.1rem;">
      <div style="font-family:'JetBrains Mono',monospace;font-size:0.7rem;color:#00A8FF;font-weight:700;letter-spacing:.1em;margin-bottom:0.45rem;">
        AUTOMATED BACKGROUND FEEDER CLI (ERICSSON ENM INTEGRATION PATTERN)
      </div>
      <div style="font-size:0.8rem;color:#CBD5E1;line-height:1.8;">
        • <strong>Continuous simulated ROP stream:</strong> <code>python -m app.radio.feeder --mode simulated --interval 5 --batches 10</code><br>
        • <strong>Watch a CSV drop folder (ENM export style):</strong> <code>python -m app.radio.feeder --mode watch --watch-dir data/rop_inbox</code><br>
        • <strong>Replay your own CSV one 15-min ROP at a time:</strong> <code>python -m app.radio.feeder --mode replay --csv path/to/my_data.csv</code>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)
