"""Pluggable RAN 15-minute ROP (Result Output Period) Stream Feeder.

Mirrors the real Ericsson ENM -> Data Pipeline -> Scoring API architecture using
an adapter pattern (`ROPSource`). Operators can swap the data source without
modifying scoring, storage, or alerting code:

  - SimulatedROPSource     : Live 15-minute synthetic cell tower counter stream
  - CSVDropFolderROPSource : Watches a drop folder for incoming PM CSV files (ENM pattern)
  - CSVReplayROPSource     : Replays any real historical CSV one 15-min ROP at a time

To integrate real Ericsson ENM / 3GPP TS 28.532 PM counters in production,
implement a single `ROPSource` subclass returning the 7 standardized KPI fields.
"""

from __future__ import annotations

import argparse
import shutil
import time
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

import httpx
import numpy as np
import pandas as pd
from loguru import logger

from app.radio.simulate import (
    ANOMALY_TYPES,
    KPI_COLUMNS,
    _diurnal_weekly_curve,
    load_radio_csv,
)


class ROPSource(ABC):
    """Adapter interface for any 15-minute RAN KPI data source."""

    source_name: str = "generic_rop"

    @abstractmethod
    def next_batch(self) -> list[dict[str, Any]]:
        """Return the next ROP batch of cell KPI dicts (empty list if none ready)."""


class SimulatedROPSource(ROPSource):
    """Generates live 15-minute ROP counter batches for N cells with optional fault injection."""

    source_name = "simulated_rop"

    def __init__(
        self,
        n_cells: int = 50,
        start_timestamp: Optional[datetime] = None,
        step_minutes: int = 15,
        fault_probability: float = 0.02,
        seed: int = 101,
    ) -> None:
        self.n_cells = n_cells
        self.current_ts = start_timestamp or datetime(2026, 3, 16, 0, 0, 0)
        self.step_minutes = step_minutes
        self.fault_probability = fault_probability
        self.rng = np.random.default_rng(seed)

        # Stable per-cell physical profiles
        self._profiles: list[dict[str, float | str]] = []
        for i in range(n_cells):
            self._profiles.append(
                {
                    "cell_id": f"CELL_{i + 1:03d}",
                    "load_scale": float(self.rng.uniform(0.68, 1.32)),
                    "base_sinr": float(self.rng.uniform(13.0, 19.5)),
                    "base_ho": float(self.rng.uniform(98.3, 99.5)),
                    "base_dcr": float(self.rng.uniform(0.35, 0.90)),
                    "phase_shift": float(self.rng.uniform(-0.6, 0.6)),
                }
            )

    def _apply_fault(self, row: dict[str, Any], fault_type: str) -> dict[str, Any]:
        """Apply realistic physical fault signature for a single cell ROP reading."""
        r = dict(row)
        if fault_type == "outage":
            r["traffic_gb"] = round(float(r["traffic_gb"] * self.rng.uniform(0.0, 0.02)), 4)
            r["active_users"] = float(self.rng.integers(0, 3))
            r["prb_utilization_pct"] = round(float(self.rng.uniform(0.2, 2.2)), 2)
            r["throughput_mbps"] = round(float(self.rng.uniform(0.0, 1.0)), 2)
            r["drop_call_rate_pct"] = round(float(self.rng.uniform(15.0, 32.0)), 3)
            r["handover_success_pct"] = round(float(self.rng.uniform(52.0, 72.0)), 3)
        elif fault_type == "congestion":
            r["active_users"] = round(max(r["active_users"] * float(self.rng.uniform(1.8, 2.3)), 165.0), 2)
            r["prb_utilization_pct"] = round(float(self.rng.uniform(95.8, 99.6)), 2)
            r["traffic_gb"] = round(float(r["traffic_gb"] * self.rng.uniform(1.3, 1.6)), 4)
            r["throughput_mbps"] = round(float(r["throughput_mbps"] * self.rng.uniform(0.24, 0.40)), 2)
            r["drop_call_rate_pct"] = round(min(40.0, r["drop_call_rate_pct"] + float(self.rng.uniform(2.0, 4.0))), 3)
        elif fault_type == "interference":
            r["avg_sinr_db"] = round(max(-5.0, r["avg_sinr_db"] - float(self.rng.uniform(7.0, 11.0))), 3)
            r["drop_call_rate_pct"] = round(
                min(45.0, r["drop_call_rate_pct"] * float(self.rng.uniform(3.5, 5.5)) + float(self.rng.uniform(1.8, 3.5))),
                3,
            )
            r["throughput_mbps"] = round(float(r["throughput_mbps"] * self.rng.uniform(0.45, 0.68)), 2)
        elif fault_type == "handover_failure":
            r["handover_success_pct"] = round(
                max(55.0, r["handover_success_pct"] - float(self.rng.uniform(12.0, 22.0))), 3
            )
            r["drop_call_rate_pct"] = round(
                min(40.0, r["drop_call_rate_pct"] + float(self.rng.uniform(1.4, 3.0))), 3
            )
        return r

    def next_batch(
        self,
        fault_overrides: Optional[dict[str, str]] = None,
        cell_subset: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        """Generate one 15-minute ROP batch across all cells (or `cell_subset`) and advance clock."""
        ts_idx = pd.DatetimeIndex([self.current_ts])
        ts_iso = self.current_ts.isoformat()
        overrides = fault_overrides or {}
        allowed = set(cell_subset) if cell_subset else None

        batch: list[dict[str, Any]] = []
        for prof in self._profiles:
            cid = str(prof["cell_id"])
            if allowed is not None and cid not in allowed:
                continue

            diurnal = float(_diurnal_weekly_curve(ts_idx, float(prof["phase_shift"]))[0])
            demand = float(np.clip(diurnal * float(prof["load_scale"]) + self.rng.normal(0, 0.04), 0.14, 1.40))
            users = float(np.clip(130.0 * demand + self.rng.normal(0, 4.0), 3.0, 235.0))
            prb = float(np.clip(8.5 + 0.41 * users + self.rng.normal(0, 2.0), 4.0, 90.0))
            sinr = float(np.clip(float(prof["base_sinr"]) - 0.045 * prb + self.rng.normal(0, 0.55), 4.5, 25.0))
            traffic = float(np.clip(0.030 * users * (0.68 + 0.024 * sinr) + self.rng.normal(0, 0.10), 0.05, 30.0))
            tp = float(np.clip((20.0 + 3.1 * sinr) * (1.0 - 0.0068 * prb) + self.rng.normal(0, 1.6), 5.0, 145.0))
            dcr = float(
                np.clip(
                    float(prof["base_dcr"])
                    + 0.009 * max(prb - 62.0, 0.0)
                    + 0.055 * max(12.5 - sinr, 0.0)
                    + self.rng.normal(0, 0.10),
                    0.05,
                    4.0,
                )
            )
            ho = float(
                np.clip(
                    float(prof["base_ho"])
                    - 0.015 * max(prb - 68.0, 0.0)
                    - 0.055 * max(11.0 - sinr, 0.0)
                    + self.rng.normal(0, 0.20),
                    93.5,
                    99.95,
                )
            )

            row: dict[str, Any] = {
                "timestamp": ts_iso,
                "cell_id": cid,
                "traffic_gb": round(traffic, 4),
                "active_users": round(users, 2),
                "prb_utilization_pct": round(prb, 2),
                "drop_call_rate_pct": round(dcr, 3),
                "handover_success_pct": round(ho, 3),
                "avg_sinr_db": round(sinr, 3),
                "throughput_mbps": round(tp, 2),
            }

            if cid in overrides and overrides[cid] in ANOMALY_TYPES:
                row = self._apply_fault(row, overrides[cid])
            elif self.fault_probability > 0 and self.rng.random() < self.fault_probability:
                fault = str(self.rng.choice(ANOMALY_TYPES))
                row = self._apply_fault(row, fault)

            batch.append(row)

        self.current_ts += timedelta(minutes=self.step_minutes)
        return batch


class CSVDropFolderROPSource(ROPSource):
    """Watches a folder for incoming PM CSV files (Ericsson ENM file-drop pattern)."""

    source_name = "csv_drop_folder"

    def __init__(
        self,
        watch_dir: str | Path = "data/rop_inbox",
        processed_dir: str | Path = "data/rop_processed",
    ) -> None:
        self.watch_dir = Path(watch_dir)
        self.processed_dir = Path(processed_dir)
        self.watch_dir.mkdir(parents=True, exist_ok=True)
        self.processed_dir.mkdir(parents=True, exist_ok=True)

    def next_batch(self) -> list[dict[str, Any]]:
        csv_files = sorted(self.watch_dir.glob("*.csv"))
        if not csv_files:
            return []
        target = csv_files[0]
        df = load_radio_csv(target)
        rows = [
            {
                "timestamp": pd.to_datetime(r["timestamp"]).isoformat(),
                "cell_id": str(r["cell_id"]),
                **{k: float(r[k]) for k in KPI_COLUMNS},
            }
            for _, r in df.iterrows()
        ]
        dest = self.processed_dir / target.name
        shutil.move(str(target), str(dest))
        logger.info(f"Processed ROP CSV {target.name} ({len(rows)} rows) -> {dest}")
        return rows


class CSVReplayROPSource(ROPSource):
    """Replays any real historical KPI CSV one 15-minute timestamp batch at a time."""

    source_name = "csv_replay"

    def __init__(self, csv_path: str | Path) -> None:
        df = load_radio_csv(csv_path)
        self._timestamps = sorted(df["timestamp"].unique())
        self._groups = {
            ts: grp.reset_index(drop=True) for ts, grp in df.groupby("timestamp", sort=True)
        }
        self._cursor = 0

    def next_batch(self) -> list[dict[str, Any]]:
        if self._cursor >= len(self._timestamps):
            return []
        ts = self._timestamps[self._cursor]
        self._cursor += 1
        grp = self._groups[ts]
        return [
            {
                "timestamp": pd.to_datetime(r["timestamp"]).isoformat(),
                "cell_id": str(r["cell_id"]),
                **{k: float(r[k]) for k in KPI_COLUMNS},
            }
            for _, r in grp.iterrows()
        ]


class RANStreamFeeder:
    """Streams ROP batches from any `ROPSource` into the FastAPI `/ingest/rop` endpoint."""

    def __init__(
        self,
        source: ROPSource,
        api_url: str = "http://127.0.0.1:8000/ingest/rop",
        persist: bool = True,
        use_llm: bool = False,
        webhook_url: Optional[str] = None,
        client: Optional[Any] = None,
    ) -> None:
        self.source = source
        self.api_url = api_url
        self.persist = persist
        self.use_llm = use_llm
        self.webhook_url = webhook_url
        self._client = client

    def send_batch(
        self,
        rows: list[dict[str, Any]],
        rop_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """POST a single ROP batch to `/ingest/rop` and return the API JSON response."""
        payload: dict[str, Any] = {
            "rop_id": rop_id,
            "source": self.source.source_name,
            "rows": rows,
            "persist": self.persist,
            "use_llm": self.use_llm,
            "webhook_url": self.webhook_url,
        }
        if self._client is not None:
            resp = self._client.post(self.api_url, json=payload)
        else:
            resp = httpx.post(self.api_url, json=payload, timeout=30.0)
        resp.raise_for_status()
        return resp.json()

    def run(self, interval_sec: float = 5.0, max_batches: Optional[int] = 10) -> list[dict[str, Any]]:
        """Continuously emit ROP batches every `interval_sec` seconds."""
        summaries: list[dict[str, Any]] = []
        sent = 0
        while max_batches is None or sent < max_batches:
            batch = self.source.next_batch()
            if not batch:
                if isinstance(self.source, CSVReplayROPSource):
                    logger.info("CSV replay reached end of dataset.")
                    break
                time.sleep(interval_sec)
                continue

            rop_id = f"ROP-{sent + 1:04d}"
            res = self.send_batch(batch, rop_id=rop_id)
            summaries.append(res)
            sent += 1
            logger.info(
                f"[{res['rop_id']}] source={res['source']} rows={res['received_rows']} "
                f"alerts={res['anomalies_detected']} latency={res['latency_ms']}ms"
            )
            if max_batches is None or sent < max_batches:
                time.sleep(interval_sec)
        return summaries


def main() -> None:
    parser = argparse.ArgumentParser(description="Stream 15-min RAN ROP KPI batches into FastAPI /ingest/rop.")
    parser.add_argument(
        "--mode",
        choices=["simulated", "watch", "replay"],
        default="simulated",
        help="ROP source adapter mode (default: simulated)",
    )
    parser.add_argument("--api-url", type=str, default="http://127.0.0.1:8000/ingest/rop")
    parser.add_argument("--cells", type=int, default=50, help="Cells for simulated mode")
    parser.add_argument("--interval", type=float, default=5.0, help="Seconds between ROP batches")
    parser.add_argument("--batches", type=int, default=5, help="Max batches (0 = run forever)")
    parser.add_argument("--csv", type=str, default=None, help="CSV path for replay mode")
    parser.add_argument("--watch-dir", type=str, default="data/rop_inbox", help="Folder for watch mode")
    parser.add_argument("--fault-prob", type=float, default=0.025, help="Per-cell fault probability (simulated)")
    parser.add_argument("--webhook-url", type=str, default=None, help="Optional alert webhook URL")
    args = parser.parse_args()

    if args.mode == "simulated":
        source: ROPSource = SimulatedROPSource(
            n_cells=args.cells,
            fault_probability=args.fault_prob,
        )
    elif args.mode == "watch":
        source = CSVDropFolderROPSource(watch_dir=args.watch_dir)
    else:
        if not args.csv:
            raise ValueError("--csv is required when --mode replay is selected.")
        source = CSVReplayROPSource(csv_path=args.csv)

    feeder = RANStreamFeeder(
        source=source,
        api_url=args.api_url,
        webhook_url=args.webhook_url,
    )
    max_b = None if args.batches <= 0 else args.batches
    feeder.run(interval_sec=args.interval, max_batches=max_b)


if __name__ == "__main__":
    main()
