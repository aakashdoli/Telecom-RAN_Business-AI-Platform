"""Tests for Radio Network Q&A integration inside AICopilot."""

from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai_insights.copilot import AICopilot
from app.database.models import Base
from app.radio.loader import RadioETLPipeline
from app.radio.simulate import generate_radio_kpis


def test_copilot_answers_radio_network_queries(tmp_path: Path):
    db_url = f"sqlite:///{tmp_path / 'copilot_radio.db'}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine)

    df = generate_radio_kpis(n_cells=3, days=2, seed=42)
    with TestingSession() as db:
        loader = RadioETLPipeline(db=db)
        loader.load_dataframe(df, replace=True)
        loader.save_alerts(
            [
                {
                    "timestamp": "2026-03-03T18:15:00",
                    "cell_id": "CELL_002",
                    "model_name": "lof_novelty",
                    "anomaly_score": 8.4,
                    "severity": "Critical",
                    "likely_cause": "interference",
                    "actual_anomaly_type": "interference",
                    "top_kpis": [{"kpi": "avg_sinr_db", "z_score": -9.5}],
                    "explanation": "Cell CELL_002: SINR dropped 9.0 dB at 18:15. Likely interference.",
                    "next_check": "Inspect UL/DL interference counters.",
                    "explanation_source": "template",
                }
            ],
            replace=True,
        )

        copilot = AICopilot()
        copilot.db = db

        r_overview = copilot.ask("Give me a radio network status overview")
        assert "CELL_002" in r_overview["response"]
        assert "Radio Network Operations Overview" in r_overview["response"]

        r_cell = copilot.ask("Tell me about CELL_002")
        assert "CELL_002" in r_cell["response"]
        assert "Avg SINR" in r_cell["response"]

        r_interf = copilot.ask("Explain recent radio interference alerts")
        assert "Interference" in r_interf["response"]
        assert "CELL_002" in r_interf["response"]

        r_model = copilot.ask("Compare radio anomaly detector models")
        assert "Detector" in r_model["response"] or "lof_novelty" in r_model["response"]
        assert "100.0%" not in r_model["response"]
