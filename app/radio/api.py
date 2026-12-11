"""FastAPI inference and alert-retrieval service for Radio Network KPI monitoring.

Endpoints:
  - GET  /health
  - POST /score
  - GET  /cells/{cell_id}/alerts
"""

from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
import joblib
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.models import CellKPI, RadioAlert
from app.database.session import get_db, init_db
from app.radio.detectors import IsolationForestDetector
from app.radio.explain import build_fact_summary, explain_alert
from app.radio.features import RadioFeaturePipeline, time_split
from app.radio.loader import RadioETLPipeline
from app.radio.security import (
    MAX_BATCH_ROWS,
    add_security_headers,
    sanitize_cell_id,
    validate_webhook_url,
    verify_api_key,
)
from app.radio.simulate import generate_radio_kpis

DEFAULT_MODEL_PATH = Path("models/radio_detector.pkl")


class CellKPIRow(BaseModel):
    timestamp: datetime
    cell_id: str = Field(..., min_length=1, max_length=64, examples=["CELL_012"])
    traffic_gb: float = Field(..., ge=0.0)
    active_users: float = Field(..., ge=0.0)
    prb_utilization_pct: float = Field(..., ge=0.0, le=100.0)
    drop_call_rate_pct: float = Field(..., ge=0.0, le=100.0)
    handover_success_pct: float = Field(..., ge=0.0, le=100.0)
    avg_sinr_db: float = Field(..., ge=-30.0, le=50.0)
    throughput_mbps: float = Field(..., ge=0.0)

    @field_validator("cell_id")
    @classmethod
    def _validate_cell_id(cls, value: str) -> str:
        return sanitize_cell_id(value)


class ScoreRequest(BaseModel):
    rows: list[CellKPIRow] = Field(..., min_length=1, max_length=MAX_BATCH_ROWS)
    use_llm: bool = Field(
        default=False,
        description="If true and GEMINI_API_KEY or AWS Bedrock creds are set, enrich alerts with LLM text.",
    )


class KPIContributionOut(BaseModel):
    kpi: str
    value: float
    baseline: float
    z_score: float
    ratio: Optional[float] = None
    delta: float
    direction: str


class ScoredRowOut(BaseModel):
    cell_id: str
    timestamp: str
    anomaly_score: float
    threshold: float
    is_anomaly: bool
    top_contributing_kpis: list[KPIContributionOut]
    likely_cause: Optional[str] = None
    explanation: Optional[str] = None
    next_check: Optional[str] = None


class ScoreResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model_name: str
    count: int
    anomalies_detected: int
    results: list[ScoredRowOut]


class AlertOut(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    id: int
    timestamp: str
    cell_id: str
    model_name: str
    anomaly_score: float
    severity: str
    likely_cause: str
    top_kpis: list[dict[str, Any]]
    explanation: str
    next_check: str
    explanation_source: str


class CellAlertsResponse(BaseModel):
    cell_id: str
    count: int
    alerts: list[AlertOut]


class ROPIngestRequest(BaseModel):
    """15-minute Result Output Period (ROP) batch sent by a RAN OSS/NMS feeder."""

    rop_id: Optional[str] = Field(default=None, max_length=64, examples=["ROP-20260316-1900"])
    source: str = Field(
        default="ran_feeder", max_length=64, examples=["ran_oss", "csv_drop", "simulated_rop"]
    )
    rows: list[CellKPIRow] = Field(..., min_length=1, max_length=MAX_BATCH_ROWS)
    persist: bool = Field(default=True, description="Persist KPIs and detected alerts into SQL DB.")
    use_llm: bool = Field(default=False, description="Optionally use Gemini/Bedrock if credentials exist.")
    webhook_url: Optional[str] = Field(
        default=None,
        max_length=512,
        description="Optional HTTPS webhook URL (Slack/Teams/ServiceNow); private/metadata IPs blocked.",
    )


class ROPIngestResponse(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    rop_id: str
    source: str
    model_name: str
    received_rows: int
    persisted_kpis: int
    anomalies_detected: int
    persisted_alerts: int
    webhook_dispatched: bool
    latency_ms: float
    results: list[ScoredRowOut]


class RadioModelBundle:
    """Lazy loader for the trained feature pipeline and anomaly detector."""

    def __init__(self, model_path: Path = DEFAULT_MODEL_PATH) -> None:
        self.model_path = model_path
        self._bundle: Optional[dict[str, Any]] = None

    def set_bundle(self, bundle: dict[str, Any]) -> None:
        self._bundle = bundle

    def get_bundle(self) -> dict[str, Any]:
        if self._bundle is not None:
            return self._bundle

        if self.model_path.exists():
            logger.info(f"Loading Radio anomaly model from {self.model_path}")
            self._bundle = joblib.load(self.model_path)
            return self._bundle

        logger.warning(
            f"Model artifact not found at {self.model_path}; training quick fallback model offline."
        )
        df = generate_radio_kpis(n_cells=10, days=7, seed=42, train_days=5)
        train_df, _ = time_split(df, train_days=5)
        pipe = RadioFeaturePipeline().fit(train_df)
        X_train = pipe.transform(train_df)
        det = IsolationForestDetector(contamination=0.02, n_estimators=100, random_state=42)
        det.fit(X_train, feature_names=pipe.feature_names_)
        self._bundle = {
            "pipeline": pipe,
            "detector": det,
            "model_name": det.name,
            "dataset_source": "fallback_bootstrap",
        }
        return self._bundle

    @property
    def is_loaded(self) -> bool:
        return self._bundle is not None or self.model_path.exists()


model_registry = RadioModelBundle()

@asynccontextmanager
async def _lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Telecom RAN & Business AI — Radio KPI Anomaly API",
    description="Real-time anomaly scoring, 15-min ROP ingestion, and explainable alert retrieval for 4G/5G RAN cell KPIs.",
    version="1.0.0",
    lifespan=_lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.middleware("http")(add_security_headers)

from app.web_api import router as web_ui_router  # noqa: E402

app.include_router(web_ui_router)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Service liveness check with model & database status."""
    init_db()
    cells_in_db = int(db.query(func.count(func.distinct(CellKPI.cell_id))).scalar() or 0)
    alerts_in_db = int(db.query(func.count(RadioAlert.id)).scalar() or 0)
    model_name = None
    if model_registry.is_loaded:
        bundle = model_registry.get_bundle()
        model_name = bundle.get("model_name")
    return {
        "status": "ok",
        "model": model_name or "unloaded_fallback_ready",
        "trained": model_registry.is_loaded,
        "cells_in_db": cells_in_db,
        "alerts_in_db": alerts_in_db,
    }


def _score_rows_internal(
    rows: list[CellKPIRow],
    use_llm: bool = False,
) -> tuple[str, float, list[ScoredRowOut]]:
    """Shared scoring + explanation helper used by /score and /ingest/rop."""
    bundle = model_registry.get_bundle()
    pipeline: RadioFeaturePipeline = bundle["pipeline"]
    detector = bundle["detector"]
    model_name = str(bundle.get("model_name", getattr(detector, "name", "unknown")))

    df = pd.DataFrame([row.model_dump() for row in rows])
    X = pipeline.transform(df, history_df=None)
    scores = detector.score_samples(X)
    preds = detector.predict(X)
    threshold = float(getattr(detector, "threshold_", 0.0))

    results: list[ScoredRowOut] = []
    for idx, row_obj in enumerate(rows):
        row_dict = row_obj.model_dump()
        score_val = float(scores[idx])
        is_anom = bool(int(preds[idx]) == 1)
        contribs = [
            KPIContributionOut(**c.to_dict())
            for c in pipeline.top_contributing_kpis(row_dict, top_k=3)
        ]

        likely_cause = None
        explanation = None
        next_check = None
        if is_anom:
            facts = build_fact_summary(row_dict, pipeline=pipeline, anomaly_score=score_val)
            exp = explain_alert(facts, use_llm=use_llm)
            likely_cause = exp.likely_cause
            explanation = exp.explanation
            next_check = exp.next_check

        results.append(
            ScoredRowOut(
                cell_id=row_obj.cell_id,
                timestamp=row_obj.timestamp.isoformat(),
                anomaly_score=round(score_val, 4),
                threshold=round(threshold, 4),
                is_anomaly=is_anom,
                top_contributing_kpis=contribs,
                likely_cause=likely_cause,
                explanation=explanation,
                next_check=next_check,
            )
        )
    return model_name, threshold, results


def _dispatch_webhook(
    url: str,
    rop_id: str,
    source: str,
    alerts: list[dict[str, Any]],
    resolve_dns: bool = True,
) -> bool:
    """Validate URL against SSRF and push alert payload to Slack/Teams/ServiceNow."""
    if not url or not alerts:
        return False
    safe_url = validate_webhook_url(url, resolve_dns=resolve_dns)
    payload = {
        "event": "ran_kpi_anomalies_detected",
        "rop_id": rop_id,
        "source": source,
        "alert_count": len(alerts),
        "alerts": alerts[:20],
    }
    try:
        resp = httpx.post(safe_url, json=payload, timeout=5.0)
        resp.raise_for_status()
        return True
    except Exception as exc:
        logger.warning(f"Alert webhook dispatch failed: {exc}")
        return False


@app.post("/score", response_model=ScoreResponse, dependencies=[Depends(verify_api_key)])
def score_kpis(payload: ScoreRequest) -> ScoreResponse:
    """Score a batch of cell KPI observations and return top contributing KPIs."""
    model_name, _, results = _score_rows_internal(payload.rows, use_llm=payload.use_llm)
    return ScoreResponse(
        model_name=model_name,
        count=len(results),
        anomalies_detected=sum(1 for r in results if r.is_anomaly),
        results=results,
    )


@app.post("/ingest/rop", response_model=ROPIngestResponse, dependencies=[Depends(verify_api_key)])
def ingest_rop_batch(
    payload: ROPIngestRequest,
    db: Session = Depends(get_db),
) -> ROPIngestResponse:
    """Ingest a 15-min RAN ROP batch: score, persist KPIs + alerts, and dispatch webhooks."""
    t0 = time.perf_counter()
    init_db()
    rop_id = payload.rop_id or f"ROP-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"

    webhook_target = payload.webhook_url or os.getenv("ALERT_WEBHOOK_URL", "").strip()
    if webhook_target:
        try:
            validate_webhook_url(webhook_target, resolve_dns=False)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Blocked webhook_url: {exc}",
            ) from exc

    model_name, threshold, results = _score_rows_internal(payload.rows, use_llm=payload.use_llm)

    persisted_kpis = 0
    persisted_alerts = 0
    alert_records: list[dict[str, Any]] = []

    for row_obj, res in zip(payload.rows, results):
        if res.is_anomaly:
            severity = "Critical" if (threshold > 0 and res.anomaly_score >= threshold * 1.35) else "High"
            alert_records.append(
                {
                    "timestamp": row_obj.timestamp,
                    "cell_id": row_obj.cell_id,
                    "model_name": model_name,
                    "anomaly_score": res.anomaly_score,
                    "severity": severity,
                    "likely_cause": res.likely_cause or "unknown",
                    "actual_anomaly_type": "live_stream",
                    "top_kpis": [k.model_dump() for k in res.top_contributing_kpis],
                    "explanation": res.explanation or "Anomaly detected on live ROP stream.",
                    "next_check": res.next_check or "",
                    "explanation_source": f"{payload.source}:template",
                }
            )

    if payload.persist:
        loader = RadioETLPipeline(db=db)
        kpi_df = pd.DataFrame([row.model_dump() for row in payload.rows])
        kpi_df["is_anomaly"] = [1 if r.is_anomaly else 0 for r in results]
        kpi_df["anomaly_type"] = [r.likely_cause if r.is_anomaly else "normal" for r in results]
        persisted_kpis = loader.load_dataframe(kpi_df, replace=False)
        if alert_records:
            persisted_alerts = loader.save_alerts(alert_records, replace=False)

    webhook_ok = False
    if webhook_target and alert_records:
        try:
            webhook_ok = _dispatch_webhook(webhook_target, rop_id, payload.source, alert_records)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Blocked webhook_url: {exc}",
            ) from exc

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return ROPIngestResponse(
        rop_id=rop_id,
        source=payload.source,
        model_name=model_name,
        received_rows=len(payload.rows),
        persisted_kpis=persisted_kpis,
        anomalies_detected=len(alert_records),
        persisted_alerts=persisted_alerts,
        webhook_dispatched=webhook_ok,
        latency_ms=latency_ms,
        results=results,
    )


@app.get("/alerts/recent", response_model=list[AlertOut], dependencies=[Depends(verify_api_key)])
def get_recent_alerts(
    limit: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[AlertOut]:
    """Return the most recent detected alerts across all radio cells."""
    init_db()
    rows = db.query(RadioAlert).order_by(RadioAlert.timestamp.desc(), RadioAlert.id.desc()).limit(limit).all()
    return [
        AlertOut(
            id=r.id,
            timestamp=r.timestamp.isoformat(),
            cell_id=r.cell_id,
            model_name=r.model_name,
            anomaly_score=r.anomaly_score,
            severity=r.severity,
            likely_cause=r.likely_cause,
            top_kpis=r.top_kpis or [],
            explanation=r.explanation,
            next_check=r.next_check or "",
            explanation_source=r.explanation_source,
        )
        for r in rows
    ]


@app.get("/cells/{cell_id}/alerts", response_model=CellAlertsResponse, dependencies=[Depends(verify_api_key)])
def get_cell_alerts(
    cell_id: str,
    limit: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> CellAlertsResponse:
    """Return recent detected anomalies for a specific radio cell."""
    try:
        clean_cell_id = sanitize_cell_id(cell_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    init_db()
    rows = (
        db.query(RadioAlert)
        .filter(RadioAlert.cell_id == clean_cell_id)
        .order_by(RadioAlert.timestamp.desc())
        .limit(limit)
        .all()
    )
    alerts = [
        AlertOut(
            id=r.id,
            timestamp=r.timestamp.isoformat(),
            cell_id=r.cell_id,
            model_name=r.model_name,
            anomaly_score=r.anomaly_score,
            severity=r.severity,
            likely_cause=r.likely_cause,
            top_kpis=r.top_kpis or [],
            explanation=r.explanation,
            next_check=r.next_check or "",
            explanation_source=r.explanation_source,
        )
        for r in rows
    ]
    return CellAlertsResponse(cell_id=clean_cell_id, count=len(alerts), alerts=alerts)


# Serve built React production bundle (`frontend/dist`) when available
_FRONTEND_DIST = Path("frontend/dist")
if (_FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(_FRONTEND_DIST / "assets")), name="frontend-assets")


@app.get("/", include_in_schema=False)
def serve_frontend_root():
    index_file = _FRONTEND_DIST / "index.html"
    if index_file.exists():
        return FileResponse(str(index_file))
    return {"service": "Telecom RAN & Business AI API", "docs": "/docs", "health": "/health"}


@app.get("/{full_path:path}", include_in_schema=False)
def serve_frontend_spa(full_path: str):
    if full_path.startswith(("api/", "docs", "redoc", "openapi.json", "health", "score", "ingest/", "alerts/", "cells/")):
        raise HTTPException(status_code=404, detail="Not found")
    index_file = _FRONTEND_DIST / "index.html"
    if index_file.exists():
        candidate = _FRONTEND_DIST / full_path
        if candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(index_file))
    raise HTTPException(status_code=404, detail="Not found")
