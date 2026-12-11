"""Unified REST API router powering the custom React web UI for the Telecom RAN & Business AI Platform."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai_insights.copilot import AICopilot
from app.database.models import (
    AnomalyLog,
    CellKPI,
    ForecastResult,
    KPIResult,
    OperationalData,
    RadioAlert,
)
from app.database.session import get_db, init_db
from app.radio.benchmark_hw import DEFAULT_HW_REPORT_JSON
from app.radio.evaluate import DEFAULT_REPORT_JSON
from app.radio.feeder import SimulatedROPSource
from app.radio.public_datasets import load_public_or_canonical_csv
from app.radio.security import MAX_BATCH_ROWS, MAX_CSV_UPLOAD_BYTES, sanitize_cell_id, verify_api_key
from app.radio.simulate import ANOMALY_TYPES, KPI_COLUMNS

PUBLIC_LTE_CSV = Path("data/public_lte_4g_cells.csv")
PUBLIC_LTE_REPORT_JSON = Path("reports/radio_eval_public_lte.json")

router = APIRouter(prefix="/api", tags=["Platform Web UI"])

# Stateful ROP clock for live simulator emits
_rop_clock_state: dict[str, datetime] = {}


def _read_json_if_exists(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


class EmitROPRequest(BaseModel):
    cell_id: str = Field(default="CELL_012", max_length=64)
    scenario: str = Field(default="interference")
    scope: str = Field(default="all")  # "all" | "single"
    webhook_url: Optional[str] = Field(default=None, max_length=512)


class UploadCSVRequest(BaseModel):
    filename: str = Field(default="upload.csv", max_length=256)
    csv_text: str = Field(..., min_length=1)
    max_rows: int = Field(default=500, ge=1, le=MAX_BATCH_ROWS)
    webhook_url: Optional[str] = Field(default=None, max_length=512)


class CopilotAskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)


@router.get("/overview")
def get_overview(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return live cross-workspace metrics for the Workspace Hub and global status bar."""
    init_db()
    radio_cells = int(db.query(func.count(func.distinct(CellKPI.cell_id))).scalar() or 0)
    radio_rows = int(db.query(func.count(CellKPI.id)).scalar() or 0)
    radio_alerts = int(db.query(func.count(RadioAlert.id)).scalar() or 0)
    critical_alerts = int(
        db.query(func.count(RadioAlert.id)).filter(RadioAlert.severity == "Critical").scalar() or 0
    )

    kpis = {k.name: k for k in db.query(KPIResult).all()}
    ops_rows = int(db.query(func.count(OperationalData.id)).scalar() or 0)
    biz_anomalies = int(db.query(func.count(AnomalyLog.id)).scalar() or 0)
    forecast_rows = int(db.query(func.count(ForecastResult.id)).scalar() or 0)
    regions_cnt = int(db.query(func.count(func.distinct(OperationalData.region))).scalar() or 0)

    eval_summary = _read_json_if_exists(DEFAULT_REPORT_JSON) or {}
    best_row = eval_summary["results"][0] if eval_summary.get("results") else None
    explainer_mode = str(eval_summary.get("cause_eval_detected", {}).get("mode", "template"))

    rev = kpis.get("Total Revenue")
    gm = kpis.get("Gross Margin")
    om = kpis.get("Operating Margin")
    health = kpis.get("Business Health")

    return {
        "auth_enforced": bool(os.getenv("RADIO_API_KEY", "").strip()),
        "radio": {
            "cells": radio_cells,
            "total_rops": radio_rows,
            "alerts": radio_alerts,
            "critical_alerts": critical_alerts,
            "high_alerts": max(0, radio_alerts - critical_alerts),
            "best_model": best_row["model"] if best_row else "lof_novelty",
            "best_f1": round(float(best_row["f1"]), 4) if best_row else None,
            "best_pr_auc": round(float(best_row["pr_auc"]), 4) if best_row else None,
            "best_recall": round(float(best_row["recall"]), 4) if best_row else None,
            "explainer_mode": explainer_mode,
        },
        "business": {
            "ops_rows": ops_rows,
            "anomalies": biz_anomalies,
            "forecasts": forecast_rows,
            "regions": regions_cnt,
            "total_revenue": float(rev.value) if rev else None,
            "gross_margin": float(gm.value) if gm else None,
            "operating_margin": float(om.value) if om else None,
            "business_health": float(health.value) if health else None,
        },
    }


@router.get("/radio/cells")
def get_radio_cells(db: Session = Depends(get_db)) -> dict[str, Any]:
    """List monitored radio cells and the highest-alerting default cell."""
    init_db()
    cells = [r[0] for r in db.query(CellKPI.cell_id).distinct().order_by(CellKPI.cell_id).all()]
    top_row = (
        db.query(RadioAlert.cell_id, func.count(RadioAlert.id).label("cnt"))
        .group_by(RadioAlert.cell_id)
        .order_by(func.count(RadioAlert.id).desc())
        .first()
    )
    default_cell = top_row[0] if top_row and top_row[0] in cells else (cells[0] if cells else None)
    return {"cells": cells, "default_cell": default_cell}


@router.get("/radio/telemetry/{cell_id}")
def get_cell_telemetry(
    cell_id: str,
    window: str = Query(default="4d", pattern="^(4d|14d)$"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return 15-minute KPI traces and aligned alert markers for a single cell."""
    try:
        clean_cell = sanitize_cell_id(cell_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    init_db()
    rows = (
        db.query(CellKPI)
        .filter(CellKPI.cell_id == clean_cell)
        .order_by(CellKPI.timestamp)
        .all()
    )
    if not rows:
        return {"cell_id": clean_cell, "window": window, "series": [], "alerts": []}

    max_ts = rows[-1].timestamp
    cutoff = max_ts - timedelta(days=4) if window == "4d" else rows[0].timestamp
    filtered_rows = [r for r in rows if r.timestamp >= cutoff]

    min_ts = filtered_rows[0].timestamp
    alert_rows = (
        db.query(RadioAlert)
        .filter(RadioAlert.cell_id == clean_cell, RadioAlert.timestamp >= min_ts)
        .order_by(RadioAlert.timestamp)
        .all()
    )
    alert_by_ts: dict[str, dict[str, Any]] = {}
    alerts_out: list[dict[str, Any]] = []
    for a in alert_rows:
        ts_iso = a.timestamp.isoformat()
        item = {
            "id": a.id,
            "timestamp": ts_iso,
            "anomaly_score": round(float(a.anomaly_score), 3),
            "severity": a.severity,
            "likely_cause": a.likely_cause,
            "explanation": a.explanation,
            "next_check": a.next_check or "",
        }
        alerts_out.append(item)
        alert_by_ts[ts_iso] = item

    series = []
    for r in filtered_rows:
        ts_iso = r.timestamp.isoformat()
        matched_alert = alert_by_ts.get(ts_iso)
        series.append(
            {
                "timestamp": ts_iso,
                "label": r.timestamp.strftime("%m-%d %H:%M"),
                "traffic_gb": round(float(r.traffic_gb), 3),
                "active_users": round(float(r.active_users), 1),
                "prb_utilization_pct": round(float(r.prb_utilization_pct), 2),
                "drop_call_rate_pct": round(float(r.drop_call_rate_pct), 3),
                "handover_success_pct": round(float(r.handover_success_pct), 2),
                "avg_sinr_db": round(float(r.avg_sinr_db), 2),
                "throughput_mbps": round(float(r.throughput_mbps), 2),
                "alert_cause": matched_alert["likely_cause"] if matched_alert else None,
                "alert_score": matched_alert["anomaly_score"] if matched_alert else None,
                "alert_explanation": matched_alert["explanation"] if matched_alert else None,
            }
        )

    return {
        "cell_id": clean_cell,
        "window": window,
        "series": series,
        "alerts": alerts_out,
    }


@router.get("/radio/heatmap")
def get_alert_heatmap(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return Cell x Hour alert concentration matrix for top 18 active cells."""
    init_db()
    rows = db.query(RadioAlert.cell_id, RadioAlert.timestamp).all()
    if not rows:
        return {"cells": [], "hours": list(range(24)), "matrix": [], "max_count": 0}

    df = pd.DataFrame(rows, columns=["cell_id", "timestamp"])
    df["hour"] = pd.to_datetime(df["timestamp"]).dt.hour
    top_cells = sorted(df["cell_id"].value_counts().head(18).index.tolist())
    pivot = (
        df[df["cell_id"].isin(top_cells)]
        .pivot_table(index="cell_id", columns="hour", values="timestamp", aggfunc="count", fill_value=0)
        .reindex(index=top_cells, columns=list(range(24)), fill_value=0)
    )
    matrix = pivot.to_numpy(dtype=int).tolist()
    max_cnt = int(pivot.to_numpy().max()) if pivot.size else 0
    return {"cells": top_cells, "hours": list(range(24)), "matrix": matrix, "max_count": max_cnt}


@router.get("/radio/hotspot/{cell_id}/{hour}")
def get_hotspot_detail(
    cell_id: str,
    hour: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return complete forensic breakdown for a single (cell_id, UTC hour) heatmap hotspot."""
    try:
        clean_cell = sanitize_cell_id(cell_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if hour < 0 or hour > 23:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="hour must be between 0 and 23.")

    init_db()

    # Compute network-wide max count across all (cell_id, hour) pairs to match heatmap thresholds
    all_alert_ts = db.query(RadioAlert.cell_id, RadioAlert.timestamp).all()
    max_network_count = 0
    if all_alert_ts:
        df_all = pd.DataFrame(all_alert_ts, columns=["cell_id", "timestamp"])
        df_all["hour"] = pd.to_datetime(df_all["timestamp"]).dt.hour
        top_cells = sorted(df_all["cell_id"].value_counts().head(18).index.tolist())
        piv = (
            df_all[df_all["cell_id"].isin(top_cells)]
            .pivot_table(index="cell_id", columns="hour", values="timestamp", aggfunc="count", fill_value=0)
        )
        if piv.size:
            max_network_count = int(piv.to_numpy().max())

    # Fetch all alerts for this cell and filter to the requested UTC hour
    cell_alerts = (
        db.query(RadioAlert)
        .filter(RadioAlert.cell_id == clean_cell)
        .order_by(RadioAlert.anomaly_score.desc(), RadioAlert.timestamp.desc())
        .all()
    )
    slot_alerts = [a for a in cell_alerts if a.timestamp.hour == hour]
    alert_count = len(slot_alerts)
    density_ratio = (alert_count / max_network_count) if max_network_count > 0 else 0.0

    if alert_count == 0:
        heat_tier, heat_label, heat_color = "none", "No Alerts", "#081021"
    elif density_ratio >= 0.75:
        heat_tier, heat_label, heat_color = "red", "Critical Hotspot (≥ 75% of peak)", "#E11D48"
    elif density_ratio >= 0.50:
        heat_tier, heat_label, heat_color = "amber", "Elevated Concentration (50–74% of peak)", "#D97706"
    elif density_ratio >= 0.25:
        heat_tier, heat_label, heat_color = "sky", "Moderate Activity (25–49% of peak)", "#0369A1"
    else:
        heat_tier, heat_label, heat_color = "blue", "Low Activity (< 25% of peak)", "#0C2D57"

    # Fetch all CellKPI rows for this cell at this UTC hour (to compare anomalous ROPs vs normal baseline)
    cell_kpis_all = db.query(CellKPI).filter(CellKPI.cell_id == clean_cell).all()
    hour_kpis = [k for k in cell_kpis_all if k.timestamp.hour == hour]
    kpi_by_ts = {k.timestamp.isoformat(): k for k in hour_kpis}

    alert_ts_set = {a.timestamp.isoformat() for a in slot_alerts}
    anom_kpis = [kpi_by_ts[ts] for ts in alert_ts_set if ts in kpi_by_ts]
    normal_kpis = [k for k in hour_kpis if k.timestamp.isoformat() not in alert_ts_set and not k.is_anomaly]
    if not normal_kpis:
        normal_kpis = [k for k in cell_kpis_all if not k.is_anomaly]

    kpi_meta = [
        ("avg_sinr_db", "Average SINR", "dB"),
        ("prb_utilization_pct", "PRB Utilization", "%"),
        ("throughput_mbps", "DL Throughput", "Mbps"),
        ("drop_call_rate_pct", "Drop Call Rate", "%"),
        ("handover_success_pct", "Handover Success", "%"),
        ("traffic_gb", "Traffic Volume", "GB"),
        ("active_users", "Active UEs", "UEs"),
    ]
    kpi_comparison = []
    for col, label, unit in kpi_meta:
        obs_vals = [float(getattr(k, col)) for k in anom_kpis]
        norm_vals = [float(getattr(k, col)) for k in normal_kpis]
        obs_avg = round(float(np.mean(obs_vals)), 3) if obs_vals else None
        norm_avg = round(float(np.mean(norm_vals)), 3) if norm_vals else None
        delta = round(obs_avg - norm_avg, 3) if (obs_avg is not None and norm_avg is not None) else None
        pct_diff = (
            round(((obs_avg - norm_avg) / abs(norm_avg)) * 100.0, 1)
            if (obs_avg is not None and norm_avg is not None and abs(norm_avg) > 1e-6)
            else None
        )
        kpi_comparison.append(
            {
                "kpi": col,
                "label": label,
                "unit": unit,
                "observed_avg": obs_avg,
                "baseline_avg": norm_avg,
                "delta": delta,
                "pct_diff": pct_diff,
            }
        )

    cause_breakdown: dict[str, int] = {}
    critical_count = 0
    for a in slot_alerts:
        c = a.likely_cause or "unusual_activity"
        cause_breakdown[c] = cause_breakdown.get(c, 0) + 1
        if a.severity == "Critical":
            critical_count += 1

    dominant_cause = max(cause_breakdown.items(), key=lambda kv: kv[1])[0] if cause_breakdown else None
    scores = [float(a.anomaly_score) for a in slot_alerts]

    alerts_out = []
    for a in slot_alerts:
        ts_iso = a.timestamp.isoformat()
        k_row = kpi_by_ts.get(ts_iso)
        raw_snapshot = (
            {
                "avg_sinr_db": round(float(k_row.avg_sinr_db), 2),
                "prb_utilization_pct": round(float(k_row.prb_utilization_pct), 2),
                "throughput_mbps": round(float(k_row.throughput_mbps), 2),
                "drop_call_rate_pct": round(float(k_row.drop_call_rate_pct), 3),
                "handover_success_pct": round(float(k_row.handover_success_pct), 2),
                "traffic_gb": round(float(k_row.traffic_gb), 3),
                "active_users": round(float(k_row.active_users), 1),
            }
            if k_row
            else None
        )
        alerts_out.append(
            {
                "id": a.id,
                "timestamp": ts_iso,
                "cell_id": a.cell_id,
                "model_name": a.model_name,
                "anomaly_score": round(float(a.anomaly_score), 3),
                "severity": a.severity,
                "likely_cause": a.likely_cause,
                "top_kpis": (a.top_kpis or [])[:3],
                "explanation": a.explanation,
                "next_check": a.next_check or "",
                "explanation_source": a.explanation_source,
                "raw_kpis": raw_snapshot,
            }
        )

    return {
        "cell_id": clean_cell,
        "hour": hour,
        "alert_count": alert_count,
        "max_network_count": max_network_count,
        "density_ratio": round(density_ratio, 4),
        "heat_tier": heat_tier,
        "heat_label": heat_label,
        "heat_color": heat_color,
        "critical_count": critical_count,
        "high_count": max(0, alert_count - critical_count),
        "dominant_cause": dominant_cause,
        "cause_breakdown": cause_breakdown,
        "peak_score": round(max(scores), 3) if scores else 0.0,
        "avg_score": round(float(np.mean(scores)), 3) if scores else 0.0,
        "kpi_comparison": kpi_comparison,
        "alerts": alerts_out,
    }


@router.get("/radio/alerts")
def get_radio_alerts_triage(
    cell_id: Optional[str] = Query(default=None),
    cause: Optional[str] = Query(default=None),
    sort: str = Query(default="newest", pattern="^(newest|score)$"),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return filtered triage queue plus aggregate cause/severity breakdown."""
    init_db()
    all_rows = db.query(RadioAlert).all()
    cause_counts: dict[str, int] = {k: 0 for k in ANOMALY_TYPES}
    dist_map: dict[str, dict[str, int]] = {
        k: {"cause": k, "Critical": 0, "High": 0} for k in ANOMALY_TYPES
    }
    for r in all_rows:
        c = r.likely_cause or "unusual_activity"
        cause_counts[c] = cause_counts.get(c, 0) + 1
        if c not in dist_map:
            dist_map[c] = {"cause": c, "Critical": 0, "High": 0}
        sev = "Critical" if r.severity == "Critical" else "High"
        dist_map[c][sev] += 1

    query = db.query(RadioAlert)
    if cell_id and cell_id != "ALL":
        try:
            clean_cell = sanitize_cell_id(cell_id)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        query = query.filter(RadioAlert.cell_id == clean_cell)
    if cause and cause != "ALL":
        query = query.filter(RadioAlert.likely_cause == cause)

    total_matching = query.count()
    if sort == "score":
        query = query.order_by(RadioAlert.anomaly_score.desc(), RadioAlert.timestamp.desc())
    else:
        query = query.order_by(RadioAlert.timestamp.desc(), RadioAlert.id.desc())

    items = query.limit(limit).all()
    alerts_out = [
        {
            "id": r.id,
            "timestamp": r.timestamp.isoformat(),
            "cell_id": r.cell_id,
            "model_name": r.model_name,
            "anomaly_score": round(float(r.anomaly_score), 3),
            "severity": r.severity,
            "likely_cause": r.likely_cause,
            "top_kpis": (r.top_kpis or [])[:3],
            "explanation": r.explanation,
            "next_check": r.next_check or "",
            "explanation_source": r.explanation_source,
        }
        for r in items
    ]

    return {
        "total_alerts": len(all_rows),
        "total_matching": total_matching,
        "cause_counts": cause_counts,
        "distribution": list(dist_map.values()),
        "alerts": alerts_out,
    }


@router.get("/radio/benchmarks")
def get_radio_benchmarks() -> dict[str, Any]:
    """Return primary eval, public 4G LTE eval, CPU hardware benchmark, and security controls."""
    primary = _read_json_if_exists(DEFAULT_REPORT_JSON)
    public_lte = _read_json_if_exists(PUBLIC_LTE_REPORT_JSON)
    hardware = _read_json_if_exists(DEFAULT_HW_REPORT_JSON)
    return {
        "primary": primary,
        "public_lte": public_lte,
        "public_lte_source_url": "https://github.com/mahmoudalbardan/NetworkPerformanceAnalysis/blob/main/data/train.csv",
        "hardware": hardware,
        "security": {
            "api_auth_enforced": bool(os.getenv("RADIO_API_KEY", "").strip()),
            "max_batch_rows": MAX_BATCH_ROWS,
            "max_csv_mb": int(MAX_CSV_UPLOAD_BYTES / (1024 * 1024)),
            "controls": [
                {
                    "name": "API Authentication",
                    "status": "ENFORCED" if os.getenv("RADIO_API_KEY", "").strip() else "DEV MODE",
                    "metric": "X-API-Key",
                    "detail": "Constant-time HMAC verification via RADIO_API_KEY (401 on missing/invalid key in production).",
                },
                {
                    "name": "SSRF Webhook Guard",
                    "status": "ACTIVE",
                    "metric": "HTTPS + DNS",
                    "detail": "Enforces HTTPS-only outbound webhooks and blocks localhost, RFC1918 private networks, and cloud metadata IPs.",
                },
                {
                    "name": "Injection & XSS Defense",
                    "status": "ACTIVE",
                    "metric": "ORM + Regex",
                    "detail": "Strict cell_id regex validation (^[A-Za-z0-9_.-]{1,64}$), parameterized SQLAlchemy ORM, and escaped output.",
                },
                {
                    "name": "DoS & HTTP Headers",
                    "status": "ACTIVE",
                    "metric": "5K rows / 25 MB",
                    "detail": "Batch cap (5,000 rows), CSV cap (25 MB), plus X-Frame-Options: DENY, nosniff, Referrer-Policy, and no-store.",
                },
            ],
        },
    }


@router.post("/radio/emit-rop", dependencies=[Depends(verify_api_key)])
def emit_live_rop(req: EmitROPRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Emit a simulated 15-min ROP batch directly into the FastAPI /ingest/rop pipeline."""
    from app.radio.api import CellKPIRow, ROPIngestRequest, ingest_rop_batch

    try:
        clean_cell = sanitize_cell_id(req.cell_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    init_db()
    n_cells = int(db.query(func.count(func.distinct(CellKPI.cell_id))).scalar() or 50)
    if "next_ts" not in _rop_clock_state:
        max_ts = db.query(func.max(CellKPI.timestamp)).scalar()
        base_ts = max_ts if isinstance(max_ts, datetime) else datetime(2026, 3, 16, 0, 0)
        _rop_clock_state["next_ts"] = base_ts + timedelta(minutes=15)

    next_ts = _rop_clock_state["next_ts"]
    _rop_clock_state["next_ts"] = next_ts + timedelta(minutes=15)

    source = SimulatedROPSource(n_cells=max(n_cells, 1), start_timestamp=next_ts)
    fault_map = {clean_cell: req.scenario} if req.scenario != "normal" else None
    batch_df = source.next_batch(fault_overrides=fault_map)
    if req.scope == "single":
        batch_df = batch_df[batch_df["cell_id"] == clean_cell]

    rows = [
        CellKPIRow(
            timestamp=row["timestamp"],
            cell_id=str(row["cell_id"]),
            traffic_gb=float(row["traffic_gb"]),
            active_users=float(row["active_users"]),
            prb_utilization_pct=float(row["prb_utilization_pct"]),
            drop_call_rate_pct=float(row["drop_call_rate_pct"]),
            handover_success_pct=float(row["handover_success_pct"]),
            avg_sinr_db=float(row["avg_sinr_db"]),
            throughput_mbps=float(row["throughput_mbps"]),
        )
        for _, row in batch_df.iterrows()
    ]
    ingest_req = ROPIngestRequest(
        rop_id=f"ROP-UI-{next_ts.strftime('%Y%m%d-%H%M')}",
        source="ui_live_stream",
        rows=rows,
        persist=True,
        webhook_url=req.webhook_url.strip() if req.webhook_url and req.webhook_url.strip() else None,
    )
    resp = ingest_rop_batch(ingest_req, db=db)
    return resp.model_dump()


@router.post("/radio/stream-public-lte", dependencies=[Depends(verify_api_key)])
def stream_public_lte_rop(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Stream 1 ROP interval of real operator data from the public 33-cell 4G LTE dataset into /ingest/rop."""
    from app.radio.api import CellKPIRow, ROPIngestRequest, ingest_rop_batch

    if not PUBLIC_LTE_CSV.exists():
        raise HTTPException(status_code=404, detail="Public 4G LTE CSV not found on server.")

    df_pub, schema_name = load_public_or_canonical_csv(PUBLIC_LTE_CSV)
    # Pick a representative ROP interval with all 33 cells
    ts_counts = df_pub["timestamp"].value_counts()
    target_ts = ts_counts.index[0]
    slice_df = df_pub[df_pub["timestamp"] == target_ts].head(100)

    rows = [
        CellKPIRow(
            timestamp=pd.to_datetime(row["timestamp"]).to_pydatetime(),
            cell_id=str(row["cell_id"]),
            traffic_gb=float(row["traffic_gb"]),
            active_users=float(row["active_users"]),
            prb_utilization_pct=float(row["prb_utilization_pct"]),
            drop_call_rate_pct=float(row["drop_call_rate_pct"]),
            handover_success_pct=float(row["handover_success_pct"]),
            avg_sinr_db=float(row["avg_sinr_db"]),
            throughput_mbps=float(row["throughput_mbps"]),
        )
        for _, row in slice_df.iterrows()
    ]
    ingest_req = ROPIngestRequest(
        rop_id=f"ROP-PUB-LTE-{pd.to_datetime(target_ts).strftime('%Y%m%d-%H%M')}",
        source=schema_name,
        rows=rows,
        persist=True,
    )
    resp = ingest_rop_batch(ingest_req, db=db)
    return {**resp.model_dump(), "detected_schema": schema_name}


@router.post("/radio/upload-csv", dependencies=[Depends(verify_api_key)])
def upload_radio_csv(req: UploadCSVRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Auto-detect schema (canonical, public LTE 33-cell, or lettered ROP) and score via /ingest/rop."""
    from app.radio.api import CellKPIRow, ROPIngestRequest, ingest_rop_batch

    raw_bytes = req.csv_text.encode("utf-8")
    if len(raw_bytes) > MAX_CSV_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"CSV exceeds {MAX_CSV_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
        )

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_csv = Path(tmp_dir) / "uploaded.csv"
        tmp_csv.write_bytes(raw_bytes)
        try:
            df_in, schema_name = load_public_or_canonical_csv(tmp_csv)
        except Exception as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    slice_df = df_in.head(min(req.max_rows, MAX_BATCH_ROWS))
    rows = [
        CellKPIRow(
            timestamp=pd.to_datetime(row["timestamp"]).to_pydatetime(),
            cell_id=str(row["cell_id"]),
            traffic_gb=float(row["traffic_gb"]),
            active_users=float(row["active_users"]),
            prb_utilization_pct=float(row["prb_utilization_pct"]),
            drop_call_rate_pct=float(row["drop_call_rate_pct"]),
            handover_success_pct=float(row["handover_success_pct"]),
            avg_sinr_db=float(row["avg_sinr_db"]),
            throughput_mbps=float(row["throughput_mbps"]),
        )
        for _, row in slice_df.iterrows()
    ]
    ingest_req = ROPIngestRequest(
        rop_id=f"ROP-CSV-{datetime.utcnow().strftime('%Y%m%d-%H%M%S')}",
        source=f"csv:{schema_name}",
        rows=rows,
        persist=True,
        webhook_url=req.webhook_url.strip() if req.webhook_url and req.webhook_url.strip() else None,
    )
    resp = ingest_rop_batch(ingest_req, db=db)
    return {**resp.model_dump(), "detected_schema": schema_name, "total_csv_rows": len(df_in)}


@router.get("/radio/csv-template")
def get_radio_csv_template() -> dict[str, str]:
    """Return a clean 3-row canonical 7-KPI CSV template string for download."""
    cols = ["timestamp", "cell_id", *KPI_COLUMNS]
    sample_rows = [
        "2026-03-16 12:00:00,CELL_001,2.85,142,48.2,0.52,98.9,15.4,54.2",
        "2026-03-16 12:00:00,CELL_002,3.10,160,97.8,2.40,97.1,12.8,14.5",
        "2026-03-16 12:00:00,CELL_003,2.60,131,51.0,4.85,96.2,4.2,32.1",
    ]
    return {"filename": "radio_kpi_template.csv", "csv": "\n".join([",".join(cols), *sample_rows]) + "\n"}


@router.post("/copilot/ask")
def ask_copilot(req: CopilotAskRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Query the unified Enterprise + Radio Network AI Co-Pilot."""
    init_db()
    copilot = AICopilot()
    copilot.db.close()
    copilot.db = db
    return copilot.ask(req.query)


@router.get("/business/executive")
def get_business_executive(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Return Executive BI KPIs, monthly trend, regional margins, and productivity heatmap."""
    init_db()
    kpis_rows = db.query(KPIResult).all()
    kpis = [
        {
            "name": k.name,
            "value": round(float(k.value), 2),
            "mom_growth": round(float(k.mom_growth), 2) if k.mom_growth is not None else None,
        }
        for k in kpis_rows
    ]
    latest_anom = db.query(AnomalyLog).order_by(AnomalyLog.detected_at.desc()).first()
    incident = (
        {
            "date": str(latest_anom.date),
            "metric": latest_anom.metric_name,
            "severity": latest_anom.severity,
            "confidence": round(float(latest_anom.confidence_score), 1),
            "description": latest_anom.description,
        }
        if latest_anom
        else None
    )

    ops = db.query(OperationalData).all()
    if not ops:
        return {"kpis": kpis, "incident": incident, "monthly": [], "regions": [], "heatmap": None}

    df = pd.DataFrame(
        [
            {
                "date": pd.to_datetime(d.date),
                "revenue": float(d.revenue),
                "costs": float(d.costs),
                "region": str(d.region),
                "department": str(d.department),
                "productivity": float(d.employee_productivity),
                "logistics": float(d.logistics_delay_days),
            }
            for d in ops
        ]
    )

    monthly_df = (
        df.groupby(pd.Grouper(key="date", freq="ME"))
        .agg({"revenue": "sum", "costs": "sum", "productivity": "mean"})
        .reset_index()
    )
    monthly = [
        {
            "month": row["date"].strftime("%Y-%m"),
            "revenue": round(float(row["revenue"]), 0),
            "costs": round(float(row["costs"]), 0),
            "productivity": round(float(row["productivity"]), 1),
        }
        for _, row in monthly_df.iterrows()
    ]

    reg_df = df.groupby("region").agg({"revenue": "sum", "costs": "sum", "logistics": "mean"}).reset_index()
    reg_df["margin"] = np.clip((reg_df["revenue"] - reg_df["costs"]) / reg_df["revenue"] * 100.0, 5.0, 55.0)
    reg_df = reg_df.sort_values("margin", ascending=False)
    regions = [
        {
            "region": str(r["region"]),
            "revenue": round(float(r["revenue"]), 0),
            "costs": round(float(r["costs"]), 0),
            "margin": round(float(r["margin"]), 1),
            "logistics_delay": round(float(r["logistics"]), 2),
        }
        for _, r in reg_df.iterrows()
    ]

    piv = df.pivot_table(index="department", columns="region", values="productivity", aggfunc="mean").fillna(0.0)
    heatmap = {
        "departments": piv.index.tolist(),
        "regions": piv.columns.tolist(),
        "values": [[round(float(v), 1) for v in row] for row in piv.to_numpy()],
    }

    return {
        "kpis": kpis,
        "incident": incident,
        "monthly": monthly,
        "regions": regions,
        "heatmap": heatmap,
    }


@router.get("/business/forecast")
def get_business_forecast(
    metric: str = Query(default="Total Revenue"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return 90-day history, 30-day Prophet forecast, and business incident logs."""
    init_db()
    ops = db.query(OperationalData).all()
    anomalies = db.query(AnomalyLog).order_by(AnomalyLog.detected_at.desc()).limit(30).all()
    forecasts = (
        db.query(ForecastResult)
        .filter(ForecastResult.metric_name == metric)
        .order_by(ForecastResult.forecast_date)
        .all()
    )

    series: list[dict[str, Any]] = []
    model_version = forecasts[0].model_version if forecasts else "Prophet"

    if ops:
        df_hist = pd.DataFrame(
            [
                {
                    "date": pd.to_datetime(d.date),
                    "Total Revenue": float(d.revenue),
                    "Total Costs": float(d.costs),
                    "Efficiency Score": float(d.employee_productivity),
                }
                for d in ops
            ]
        )
        if metric == "Efficiency Score":
            df_hist = df_hist.groupby("date")[metric].mean().reset_index()
        else:
            df_hist = df_hist.groupby("date")[metric].sum().reset_index()

        if forecasts:
            cutoff = pd.to_datetime(forecasts[0].forecast_date) - pd.Timedelta(days=90)
            df_hist = df_hist[df_hist["date"] >= cutoff]
        else:
            df_hist = df_hist.tail(90)

        anom_dates = {pd.to_datetime(a.date).strftime("%Y-%m-%d") for a in anomalies}
        for _, row in df_hist.iterrows():
            d_str = row["date"].strftime("%Y-%m-%d")
            series.append(
                {
                    "date": d_str,
                    "historical": round(float(row[metric]), 2),
                    "predicted": None,
                    "lower": None,
                    "upper": None,
                    "incident": round(float(row[metric]), 2) if d_str in anom_dates else None,
                }
            )

    for f in forecasts:
        series.append(
            {
                "date": pd.to_datetime(f.forecast_date).strftime("%Y-%m-%d"),
                "historical": None,
                "predicted": round(float(f.predicted_value), 2),
                "lower": round(float(f.lower_bound), 2) if f.lower_bound is not None else None,
                "upper": round(float(f.upper_bound), 2) if f.upper_bound is not None else None,
                "incident": None,
            }
        )

    incidents_out = [
        {
            "id": a.id,
            "date": str(a.date),
            "metric": a.metric_name,
            "severity": a.severity,
            "confidence": round(float(a.confidence_score), 1),
            "description": a.description,
        }
        for a in anomalies
    ]

    return {
        "metric": metric,
        "model_version": model_version,
        "series": series,
        "incidents": incidents_out,
    }


@router.post("/business/export-report")
def export_executive_report() -> dict[str, str]:
    """Generate and return the Markdown executive summary report."""
    from app.reporting.exporter import generate_executive_report

    filepath = generate_executive_report()
    content = Path(filepath).read_text(encoding="utf-8")
    return {"filename": Path(filepath).name, "markdown": content}
