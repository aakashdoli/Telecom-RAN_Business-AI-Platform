"""Tests for SQLAlchemy CellKPI and RadioAlert ETL persistence."""

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base, CellKPI
from app.radio.loader import RadioETLPipeline
from app.radio.simulate import generate_radio_kpis


def test_cell_kpi_and_alert_etl_roundtrip(tmp_path: Path):
    db_url = f"sqlite:///{tmp_path / 'test_radio.db'}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)

    df = generate_radio_kpis(n_cells=3, days=2, seed=42)

    with Session() as db:
        loader = RadioETLPipeline(db=db)
        inserted = loader.load_dataframe(df, replace=True)
        assert inserted == len(df)
        assert db.query(CellKPI).count() == len(df)

        cell_df = loader.read_kpis(cell_id="CELL_001")
        assert len(cell_df) == 2 * 96
        assert (cell_df["cell_id"] == "CELL_001").all()

        saved_alerts = loader.save_alerts(
            [
                {
                    "timestamp": "2026-03-03T18:00:00",
                    "cell_id": "CELL_001",
                    "model_name": "isolation_forest",
                    "anomaly_score": 0.42,
                    "severity": "Critical",
                    "likely_cause": "interference",
                    "actual_anomaly_type": "interference",
                    "top_kpis": [{"kpi": "avg_sinr_db", "z_score": -6.5}],
                    "explanation": "Cell CELL_001: SINR dropped 8.0 dB. Likely interference.",
                    "next_check": "Inspect UL/DL interference counters.",
                    "explanation_source": "template",
                }
            ],
            replace=True,
        )
        assert saved_alerts == 1

        alerts = loader.read_alerts(cell_id="CELL_001", limit=10)
        assert len(alerts) == 1
        assert alerts[0]["likely_cause"] == "interference"
