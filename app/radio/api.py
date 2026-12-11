"""FastAPI inference and alert-retrieval service for Radio Network KPI monitoring.

Endpoints:
  - GET  /health
  - POST /score
  - GET  /cells/{cell_id}/alerts
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import joblib
import pandas as pd
from fastapi import Depends, FastAPI, Query
from loguru import logger
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.models import CellKPI, RadioAlert
from app.database.session import get_db, init_db
from app.radio.detectors import IsolationForestDetector
from app.radio.explain import build_fact_summary, explain_alert
from app.radio.features import RadioFeaturePipeline, time_split
from app.radio.simulate import generate_radio_kpis

DEFAULT_MODEL_PATH = Path("models/radio_detector.pkl")


class CellKPIRow(BaseModel):
    timestamp: datetime
    cell_id: str = Field(..., min_length=1, examples=["CELL_012"])
    traffic_gb: float = Field(..., ge=0.0)
    active_users: float = Field(..., ge=0.0)
    prb_utilization_pct: float = Field(..., ge=0.0, le=100.0)
    drop_call_rate_pct: float = Field(..., ge=0.0, le=100.0)
    handover_success_pct: float = Field(..., ge=0.0, le=100.0)
    avg_sinr_db: float = Field(..., ge=-30.0, le=50.0)
    throughput_mbps: float = Field(..., ge=0.0)


class ScoreRequest(BaseModel):
    rows: list[CellKPIRow] = Field(..., min_length=1)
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
    title="Radio Network KPI Anomaly API",
    description="Real-time anomaly scoring and explainable alert retrieval for 4G/5G RAN cell KPIs.",
    version="1.0.0",
    lifespan=_lifespan,
)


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


@app.post("/score", response_model=ScoreResponse)
def score_kpis(payload: ScoreRequest) -> ScoreResponse:
    """Score a batch of cell KPI observations and return top contributing KPIs."""
    bundle = model_registry.get_bundle()
    pipeline: RadioFeaturePipeline = bundle["pipeline"]
    detector = bundle["detector"]
    model_name = str(bundle.get("model_name", getattr(detector, "name", "unknown")))

    df = pd.DataFrame([row.model_dump() for row in payload.rows])
    X = pipeline.transform(df, history_df=None)
    scores = detector.score_samples(X)
    preds = detector.predict(X)
    threshold = float(getattr(detector, "threshold_", 0.0))

    results: list[ScoredRowOut] = []
    for idx, row_obj in enumerate(payload.rows):
        row_dict = row_obj.model_dump()
        score_val = float(scores[idx])
        is_anom = bool(int(preds[idx]) == 1)
        contribs = [KPIContributionOut(**c.to_dict()) for c in pipeline.top_contributing_kpis(row_dict, top_k=3)]

        likely_cause = None
        explanation = None
        next_check = None
        if is_anom:
            facts = build_fact_summary(row_dict, pipeline=pipeline, anomaly_score=score_val)
            exp = explain_alert(facts, use_llm=payload.use_llm)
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

    return ScoreResponse(
        model_name=model_name,
        count=len(results),
        anomalies_detected=sum(1 for r in results if r.is_anomaly),
        results=results,
    )


@app.get("/cells/{cell_id}/alerts", response_model=CellAlertsResponse)
def get_cell_alerts(
    cell_id: str,
    limit: int = Query(default=20, ge=1, le=200),
    db: Session = Depends(get_db),
) -> CellAlertsResponse:
    """Return recent detected anomalies for a specific radio cell."""
    init_db()
    rows = (
        db.query(RadioAlert)
        .filter(RadioAlert.cell_id == cell_id)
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
    return CellAlertsResponse(cell_id=cell_id, count=len(alerts), alerts=alerts)
