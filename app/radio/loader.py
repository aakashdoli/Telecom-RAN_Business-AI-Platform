"""SQLAlchemy ETL loader for Radio Network CellKPI and RadioAlert tables.

Follows the same session/pipeline pattern as `app/etl/pipeline.py` and works
with SQLite by default or PostgreSQL via the `DATABASE_URL` environment variable.
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from loguru import logger
from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.database.models import CellKPI, RadioAlert
from app.database.session import SessionLocal, init_db
from app.radio.simulate import KPI_COLUMNS, load_or_generate_kpis, load_radio_csv


class RadioETLPipeline:
    """High-throughput ETL loader for 15-minute cell KPIs and detected alerts."""

    def __init__(self, db: Optional[Session] = None):
        if db is None:
            init_db()
            self.db = SessionLocal()
            self._owns_session = True
        else:
            self.db = db
            self._owns_session = False

    def load_dataframe(self, df: pd.DataFrame, replace: bool = True, batch_size: int = 5000) -> int:
        """Validate, clean, and bulk-insert a cell KPI DataFrame into `cell_kpis`."""
        required = ["timestamp", "cell_id", *KPI_COLUMNS]
        missing = [c for c in required if c not in df.columns]
        if missing:
            raise ValueError(f"Missing required CellKPI columns: {missing}")

        clean = df.copy()
        clean["timestamp"] = pd.to_datetime(clean["timestamp"])
        clean["cell_id"] = clean["cell_id"].astype(str)
        for col in KPI_COLUMNS:
            clean[col] = pd.to_numeric(clean[col], errors="coerce").fillna(0.0).astype(float)

        if "is_anomaly" not in clean.columns:
            clean["is_anomaly"] = False
        else:
            clean["is_anomaly"] = clean["is_anomaly"].fillna(0).astype(bool)

        if "anomaly_type" not in clean.columns:
            clean["anomaly_type"] = "normal"
        else:
            clean["anomaly_type"] = clean["anomaly_type"].fillna("normal").astype(str)

        now = datetime.utcnow()
        records: list[dict[str, Any]] = [
            {
                "timestamp": ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts,
                "cell_id": str(cell_id),
                "traffic_gb": float(traf),
                "active_users": float(users),
                "prb_utilization_pct": float(prb),
                "drop_call_rate_pct": float(dcr),
                "handover_success_pct": float(ho),
                "avg_sinr_db": float(sinr),
                "throughput_mbps": float(tp),
                "is_anomaly": bool(anom),
                "anomaly_type": str(atype),
                "created_at": now,
            }
            for ts, cell_id, traf, users, prb, dcr, ho, sinr, tp, anom, atype in zip(
                clean["timestamp"],
                clean["cell_id"],
                clean["traffic_gb"],
                clean["active_users"],
                clean["prb_utilization_pct"],
                clean["drop_call_rate_pct"],
                clean["handover_success_pct"],
                clean["avg_sinr_db"],
                clean["throughput_mbps"],
                clean["is_anomaly"],
                clean["anomaly_type"],
            )
        ]

        try:
            if replace:
                self.db.query(CellKPI).delete()
            for start in range(0, len(records), batch_size):
                self.db.execute(insert(CellKPI), records[start : start + batch_size])
            self.db.commit()
            logger.success(f"Loaded {len(records):,} CellKPI records into database.")
            return len(records)
        except Exception as exc:
            self.db.rollback()
            logger.error(f"Radio ETL load error: {exc}")
            raise

    def process_csv(self, file_path: str | Path, replace: bool = True) -> int:
        """Load a Radio KPI CSV file into `cell_kpis`."""
        logger.info(f"Starting Radio KPI ETL for {file_path}")
        df = load_radio_csv(file_path)
        return self.load_dataframe(df, replace=replace)

    def save_alerts(self, alerts: list[dict[str, Any]], replace: bool = True) -> int:
        """Persist explained radio alerts into `radio_alerts`."""
        now = datetime.utcnow()
        rows: list[dict[str, Any]] = []
        for a in alerts:
            ts = pd.to_datetime(a["timestamp"])
            rows.append(
                {
                    "timestamp": ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else ts,
                    "cell_id": str(a["cell_id"]),
                    "model_name": str(a.get("model_name", "best")),
                    "anomaly_score": float(a["anomaly_score"]),
                    "severity": str(a.get("severity", "High")),
                    "likely_cause": str(a.get("likely_cause", "unknown")),
                    "actual_anomaly_type": str(a.get("actual_anomaly_type", "unknown")),
                    "top_kpis": a.get("top_kpis", []),
                    "explanation": str(a["explanation"]),
                    "next_check": str(a.get("next_check", "")),
                    "explanation_source": str(a.get("explanation_source", "template")),
                    "created_at": now,
                }
            )

        try:
            if replace:
                self.db.query(RadioAlert).delete()
            if rows:
                self.db.execute(insert(RadioAlert), rows)
            self.db.commit()
            logger.success(f"Saved {len(rows):,} RadioAlert records into database.")
            return len(rows)
        except Exception as exc:
            self.db.rollback()
            logger.error(f"Failed to save RadioAlert records: {exc}")
            raise

    def read_kpis(self, cell_id: Optional[str] = None) -> pd.DataFrame:
        """Read CellKPI rows from the database back into a DataFrame."""
        query = self.db.query(CellKPI)
        if cell_id is not None:
            query = query.filter(CellKPI.cell_id == cell_id)
        rows = query.order_by(CellKPI.cell_id, CellKPI.timestamp).all()
        if not rows:
            return pd.DataFrame(columns=["timestamp", "cell_id", *KPI_COLUMNS, "is_anomaly", "anomaly_type"])
        return pd.DataFrame(
            [
                {
                    "timestamp": r.timestamp,
                    "cell_id": r.cell_id,
                    "traffic_gb": r.traffic_gb,
                    "active_users": r.active_users,
                    "prb_utilization_pct": r.prb_utilization_pct,
                    "drop_call_rate_pct": r.drop_call_rate_pct,
                    "handover_success_pct": r.handover_success_pct,
                    "avg_sinr_db": r.avg_sinr_db,
                    "throughput_mbps": r.throughput_mbps,
                    "is_anomaly": int(bool(r.is_anomaly)),
                    "anomaly_type": r.anomaly_type,
                }
                for r in rows
            ]
        )

    def read_alerts(self, cell_id: Optional[str] = None, limit: int = 50) -> list[dict[str, Any]]:
        """Read recent RadioAlert rows ordered newest first."""
        query = self.db.query(RadioAlert)
        if cell_id is not None:
            query = query.filter(RadioAlert.cell_id == cell_id)
        rows = query.order_by(RadioAlert.timestamp.desc()).limit(limit).all()
        return [
            {
                "id": r.id,
                "timestamp": r.timestamp.isoformat(),
                "cell_id": r.cell_id,
                "model_name": r.model_name,
                "anomaly_score": r.anomaly_score,
                "severity": r.severity,
                "likely_cause": r.likely_cause,
                "actual_anomaly_type": r.actual_anomaly_type,
                "top_kpis": r.top_kpis or [],
                "explanation": r.explanation,
                "next_check": r.next_check or "",
                "explanation_source": r.explanation_source,
            }
            for r in rows
        ]

    def close(self) -> None:
        if self._owns_session:
            self.db.close()

    def __enter__(self) -> "RadioETLPipeline":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Load Radio Network KPIs into the SQL database.")
    parser.add_argument("--csv", type=str, default=None, help="Path to CSV file (optional)")
    parser.add_argument("--cells", type=int, default=50, help="Cells to simulate if no CSV")
    parser.add_argument("--days", type=int, default=14, help="Days to simulate if no CSV")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    args = parser.parse_args()

    df, source = load_or_generate_kpis(
        csv_path=args.csv,
        n_cells=args.cells,
        days=args.days,
        seed=args.seed,
    )
    with RadioETLPipeline() as loader:
        count = loader.load_dataframe(df, replace=True)
    print(f"Loaded {count:,} CellKPI rows from {source}.")


if __name__ == "__main__":
    main()
