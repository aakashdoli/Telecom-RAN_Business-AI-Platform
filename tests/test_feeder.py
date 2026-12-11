"""Tests for pluggable 15-minute ROP stream feeder and POST /ingest/rop endpoint."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base, CellKPI, RadioAlert
from app.database.session import get_db
from app.radio.api import app, model_registry
from app.radio.detectors import RollingZScoreDetector
from app.radio.features import RadioFeaturePipeline, time_split
from app.radio.feeder import (
    CSVDropFolderROPSource,
    CSVReplayROPSource,
    RANStreamFeeder,
    SimulatedROPSource,
)
from app.radio.simulate import generate_radio_kpis


def test_simulated_rop_and_ingest_endpoint_end_to_end(tmp_path: Path):
    db_url = f"sqlite:///{tmp_path / 'stream_test.db'}"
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

    df = generate_radio_kpis(n_cells=4, days=6, anomaly_rate=0.03, seed=42, train_days=4)
    train_df, _ = time_split(df, train_days=4)
    pipe = RadioFeaturePipeline().fit(train_df)
    det = RollingZScoreDetector(contamination=0.03).fit(
        pipe.transform(train_df), feature_names=pipe.feature_names_
    )
    model_registry.set_bundle(
        {"pipeline": pipe, "detector": det, "model_name": det.name, "dataset_source": "test"}
    )

    try:
        client = TestClient(app)
        source = SimulatedROPSource(n_cells=4, fault_probability=0.0, seed=7)
        batch = source.next_batch(fault_overrides={"CELL_002": "interference"})
        assert len(batch) == 4

        mock_hook = MagicMock()
        mock_hook.raise_for_status.return_value = None

        feeder = RANStreamFeeder(
            source=source,
            api_url="/ingest/rop",
            persist=True,
            webhook_url="https://hooks.example.test/ran",
            client=client,
        )
        fake_dns = [(2, 1, 6, "", ("93.184.216.34", 443))]
        with (
            patch("app.radio.security.socket.getaddrinfo", return_value=fake_dns),
            patch("app.radio.api.httpx.post", return_value=mock_hook) as post_spy,
        ):
            res = feeder.send_batch(batch, rop_id="ROP-TEST-001")

        assert res["rop_id"] == "ROP-TEST-001"
        assert res["received_rows"] == 4
        assert res["persisted_kpis"] == 4
        assert res["anomalies_detected"] >= 1
        assert res["persisted_alerts"] >= 1
        assert res["webhook_dispatched"] is True
        assert post_spy.called

        # Verify persisted rows and /alerts/recent
        with TestingSession() as db:
            assert db.query(CellKPI).count() == 4
            assert db.query(RadioAlert).count() >= 1

        recent = client.get("/alerts/recent?limit=5")
        assert recent.status_code == 200
        alerts = recent.json()
        assert len(alerts) >= 1
        assert any(a["cell_id"] == "CELL_002" and a["likely_cause"] == "interference" for a in alerts)
    finally:
        app.dependency_overrides.clear()


def test_csv_drop_folder_and_replay_sources(tmp_path: Path):
    df = generate_radio_kpis(n_cells=2, days=1, anomaly_rate=0.0, seed=5)
    two_steps = df[df["timestamp"].isin(sorted(df["timestamp"].unique())[:2])].copy()

    # 1. CSVDropFolderROPSource moves processed file out of inbox
    inbox = tmp_path / "inbox"
    processed = tmp_path / "processed"
    inbox.mkdir()
    drop_file = inbox / "rop_001.csv"
    two_steps.to_csv(drop_file, index=False)

    drop_src = CSVDropFolderROPSource(watch_dir=inbox, processed_dir=processed)
    rows = drop_src.next_batch()
    assert len(rows) == 4
    assert not drop_file.exists()
    assert (processed / "rop_001.csv").exists()
    assert drop_src.next_batch() == []

    # 2. CSVReplayROPSource yields one 15-min timestamp batch at a time
    replay_file = tmp_path / "replay.csv"
    pd.DataFrame(two_steps).to_csv(replay_file, index=False)
    replay_src = CSVReplayROPSource(replay_file)

    b1 = replay_src.next_batch()
    b2 = replay_src.next_batch()
    b3 = replay_src.next_batch()
    assert len(b1) == 2
    assert len(b2) == 2
    assert b3 == []
