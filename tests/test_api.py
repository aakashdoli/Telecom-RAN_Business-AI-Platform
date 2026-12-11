"""Tests for app.radio.api FastAPI endpoints using TestClient."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base
from app.database.session import get_db
from app.radio.api import app, model_registry
from app.radio.detectors import RollingZScoreDetector
from app.radio.features import RadioFeaturePipeline, time_split
from app.radio.loader import RadioETLPipeline
from app.radio.simulate import generate_radio_kpis


def test_health_score_and_cell_alerts_endpoints(tmp_path: Path):
    # Isolated temp SQLite DB
    db_url = f"sqlite:///{tmp_path / 'api_test.db'}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    # Fast trained detector bundle injected into registry
    df = generate_radio_kpis(n_cells=4, days=6, anomaly_rate=0.03, seed=42, train_days=4)
    train_df, test_df = time_split(df, train_days=4)
    pipe = RadioFeaturePipeline().fit(train_df)
    X_train = pipe.transform(train_df)
    det = RollingZScoreDetector(contamination=0.03).fit(X_train, feature_names=pipe.feature_names_)
    model_registry.set_bundle(
        {"pipeline": pipe, "detector": det, "model_name": det.name, "dataset_source": "test"}
    )

    with TestingSession() as db:
        loader = RadioETLPipeline(db=db)
        loader.load_dataframe(df.head(40), replace=True)
        loader.save_alerts(
            [
                {
                    "timestamp": "2026-03-07T18:15:00",
                    "cell_id": "CELL_001",
                    "model_name": det.name,
                    "anomaly_score": 6.2,
                    "severity": "Critical",
                    "likely_cause": "congestion",
                    "actual_anomaly_type": "congestion",
                    "top_kpis": [{"kpi": "prb_utilization_pct", "z_score": 6.1}],
                    "explanation": "Cell CELL_001: PRB utilization at 98.5% at 18:15. Likely congestion.",
                    "next_check": "Check PRB load balancing.",
                    "explanation_source": "template",
                }
            ],
            replace=True,
        )

    try:
        client = TestClient(app)

        # 1. GET /health
        resp_health = client.get("/health")
        assert resp_health.status_code == 200
        body = resp_health.json()
        assert body["status"] == "ok"
        assert body["trained"] is True
        assert body["alerts_in_db"] == 1

        # 2. POST /score with one normal row and one severe outage row
        normal_row = test_df[test_df["is_anomaly"] == 0].iloc[0]
        payload = {
            "rows": [
                {
                    "timestamp": normal_row["timestamp"].isoformat(),
                    "cell_id": normal_row["cell_id"],
                    "traffic_gb": float(normal_row["traffic_gb"]),
                    "active_users": float(normal_row["active_users"]),
                    "prb_utilization_pct": float(normal_row["prb_utilization_pct"]),
                    "drop_call_rate_pct": float(normal_row["drop_call_rate_pct"]),
                    "handover_success_pct": float(normal_row["handover_success_pct"]),
                    "avg_sinr_db": float(normal_row["avg_sinr_db"]),
                    "throughput_mbps": float(normal_row["throughput_mbps"]),
                },
                {
                    "timestamp": "2026-03-07T19:00:00",
                    "cell_id": "CELL_001",
                    "traffic_gb": 0.01,
                    "active_users": 0.0,
                    "prb_utilization_pct": 0.5,
                    "drop_call_rate_pct": 28.0,
                    "handover_success_pct": 60.0,
                    "avg_sinr_db": 15.0,
                    "throughput_mbps": 0.2,
                },
            ]
        }
        resp_score = client.post("/score", json=payload)
        assert resp_score.status_code == 200
        scored = resp_score.json()
        assert scored["count"] == 2
        assert scored["results"][1]["is_anomaly"] is True
        assert len(scored["results"][1]["top_contributing_kpis"]) == 3
        assert scored["results"][1]["likely_cause"] == "outage"
        assert "CELL_001" in scored["results"][1]["explanation"]

        # 3. GET /cells/{cell_id}/alerts
        resp_alerts = client.get("/cells/CELL_001/alerts?limit=10")
        assert resp_alerts.status_code == 200
        alert_body = resp_alerts.json()
        assert alert_body["cell_id"] == "CELL_001"
        assert alert_body["count"] == 1
        assert alert_body["alerts"][0]["likely_cause"] == "congestion"
    finally:
        app.dependency_overrides.clear()
