"""Realistic 4G/5G Radio Access Network (RAN) cell KPI simulator and CSV loader.

Generates 15-minute cell-level KPI time series with diurnal/weekly seasonality,
physically consistent cross-KPI relationships, and labelled fault episodes of
four telecom anomaly types: outage, congestion, interference, handover_failure.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

KPI_COLUMNS: list[str] = [
    "traffic_gb",
    "active_users",
    "prb_utilization_pct",
    "drop_call_rate_pct",
    "handover_success_pct",
    "avg_sinr_db",
    "throughput_mbps",
]

REQUIRED_COLUMNS: list[str] = ["timestamp", "cell_id", *KPI_COLUMNS]

ANOMALY_TYPES: tuple[str, ...] = (
    "outage",
    "congestion",
    "interference",
    "handover_failure",
)


def _ar1_noise(rng: np.random.Generator, n: int, phi: float, scale: float) -> np.ndarray:
    """Generate zero-mean AR(1) autocorrelated noise."""
    eps = rng.normal(0.0, scale * np.sqrt(max(1.0 - phi**2, 1e-6)), size=n)
    out = np.empty(n, dtype=np.float64)
    val = 0.0
    for i in range(n):
        val = phi * val + eps[i]
        out[i] = val
    return out


def _diurnal_weekly_curve(timestamps: pd.DatetimeIndex, phase_shift_hours: float) -> np.ndarray:
    """Return normalized traffic intensity in [0.18, 1.05] with daily + weekly cycles."""
    hours = (
        timestamps.hour.to_numpy(dtype=np.float64)
        + timestamps.minute.to_numpy(dtype=np.float64) / 60.0
        + phase_shift_hours
    ) % 24.0
    is_weekend = (timestamps.dayofweek.to_numpy() >= 5).astype(np.float64)

    # Bimodal telecom profile: quiet night (~04:00), morning ramp (~10:30), evening peak (~19:30)
    morning_bump = 0.34 * np.exp(-0.5 * ((hours - 10.5) / 2.8) ** 2)
    evening_peak = 0.56 * np.exp(-0.5 * ((hours - 19.5) / 3.4) ** 2)
    midday_floor = 0.22 * np.exp(-0.5 * ((hours - 14.5) / 3.2) ** 2)
    base_curve = 0.20 + morning_bump + midday_floor + evening_peak

    # Quieter weekends (~18% lower morning/business load)
    weekend_scale = 1.0 - 0.18 * is_weekend
    return np.clip(base_curve * weekend_scale, 0.16, 1.05)


def _inject_anomalies(
    df: pd.DataFrame,
    n_cells: int,
    steps_per_cell: int,
    anomaly_rate: float,
    train_days: int,
    steps_per_day: int,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Inject non-overlapping multi-interval anomalies stratified across train and test."""
    df = df.copy()
    df["is_anomaly"] = 0
    df["anomaly_type"] = "normal"

    if anomaly_rate <= 0 or steps_per_cell < 12:
        return df

    total_rows = n_cells * steps_per_cell
    target_points = max(len(ANOMALY_TYPES), int(round(total_rows * anomaly_rate)))

    split_step = min(max(8, train_days * steps_per_day), steps_per_cell - 4)
    # Allocate anomalies proportionally to train and test windows so both have ~anomaly_rate
    has_split = 8 < split_step < (steps_per_cell - 4)
    if has_split:
        train_frac = split_step / steps_per_cell
        train_target = int(round(target_points * train_frac))
        test_target = max(len(ANOMALY_TYPES), target_points - train_target)
        windows = [
            (8, split_step - 1, train_target),
            (split_step + 1, steps_per_cell - 1, test_target),
        ]
    else:
        windows = [(4, steps_per_cell - 1, target_points)]

    occupied = np.zeros((n_cells, steps_per_cell), dtype=bool)
    type_cursor = 0

    for w_start, w_end, w_target in windows:
        if w_end - w_start < 4 or w_target <= 0:
            continue
        injected = 0
        attempts = 0
        max_attempts = max(2000, w_target * 40)
        while injected < w_target and attempts < max_attempts:
            attempts += 1
            cell_idx = int(rng.integers(0, n_cells))
            remaining = w_target - injected
            max_dur = min(4, remaining, w_end - w_start)
            if max_dur < 1:
                break
            dur = int(rng.integers(2, max_dur + 1)) if max_dur >= 2 else 1
            start = int(rng.integers(w_start, w_end - dur + 1))

            # Leave a 2-step buffer between incidents on the same cell
            buf_lo = max(0, start - 2)
            buf_hi = min(steps_per_cell, start + dur + 2)
            if occupied[cell_idx, buf_lo:buf_hi].any():
                continue

            occupied[cell_idx, start : start + dur] = True
            atype = ANOMALY_TYPES[type_cursor % len(ANOMALY_TYPES)]
            type_cursor += 1

            row_start = cell_idx * steps_per_cell + start
            row_idx = np.arange(row_start, row_start + dur)

            if atype == "outage":
                df.iloc[row_idx, df.columns.get_loc("traffic_gb")] *= rng.uniform(
                    0.0, 0.025, size=dur
                )
                df.iloc[row_idx, df.columns.get_loc("active_users")] = rng.integers(
                    0, 3, size=dur
                ).astype(float)
                df.iloc[row_idx, df.columns.get_loc("prb_utilization_pct")] = rng.uniform(
                    0.1, 2.5, size=dur
                )
                df.iloc[row_idx, df.columns.get_loc("throughput_mbps")] = rng.uniform(
                    0.0, 1.2, size=dur
                )
                df.iloc[row_idx, df.columns.get_loc("drop_call_rate_pct")] = rng.uniform(
                    14.0, 34.0, size=dur
                )
                df.iloc[row_idx, df.columns.get_loc("handover_success_pct")] = rng.uniform(
                    50.0, 74.0, size=dur
                )
            elif atype == "congestion":
                users_col = df.columns.get_loc("active_users")
                prb_col = df.columns.get_loc("prb_utilization_pct")
                traf_col = df.columns.get_loc("traffic_gb")
                tp_col = df.columns.get_loc("throughput_mbps")
                dcr_col = df.columns.get_loc("drop_call_rate_pct")

                df.iloc[row_idx, users_col] = np.maximum(
                    df.iloc[row_idx, users_col].to_numpy() * rng.uniform(1.75, 2.35, size=dur),
                    160.0,
                )
                df.iloc[row_idx, prb_col] = rng.uniform(95.5, 99.8, size=dur)
                df.iloc[row_idx, traf_col] *= rng.uniform(1.30, 1.65, size=dur)
                df.iloc[row_idx, tp_col] *= rng.uniform(0.22, 0.42, size=dur)
                df.iloc[row_idx, dcr_col] = np.clip(
                    df.iloc[row_idx, dcr_col].to_numpy() + rng.uniform(1.8, 4.2, size=dur),
                    0.0,
                    40.0,
                )
            elif atype == "interference":
                sinr_col = df.columns.get_loc("avg_sinr_db")
                dcr_col = df.columns.get_loc("drop_call_rate_pct")
                tp_col = df.columns.get_loc("throughput_mbps")

                df.iloc[row_idx, sinr_col] = np.clip(
                    df.iloc[row_idx, sinr_col].to_numpy() - rng.uniform(6.5, 11.5, size=dur),
                    -6.0,
                    25.0,
                )
                df.iloc[row_idx, dcr_col] = np.clip(
                    df.iloc[row_idx, dcr_col].to_numpy() * rng.uniform(3.2, 5.5, size=dur)
                    + rng.uniform(1.8, 4.0, size=dur),
                    0.0,
                    45.0,
                )
                df.iloc[row_idx, tp_col] *= rng.uniform(0.45, 0.70, size=dur)
            elif atype == "handover_failure":
                ho_col = df.columns.get_loc("handover_success_pct")
                dcr_col = df.columns.get_loc("drop_call_rate_pct")

                df.iloc[row_idx, ho_col] = np.clip(
                    df.iloc[row_idx, ho_col].to_numpy() - rng.uniform(11.0, 23.0, size=dur),
                    52.0,
                    95.0,
                )
                df.iloc[row_idx, dcr_col] = np.clip(
                    df.iloc[row_idx, dcr_col].to_numpy() + rng.uniform(1.2, 3.2, size=dur),
                    0.0,
                    40.0,
                )

            df.iloc[row_idx, df.columns.get_loc("is_anomaly")] = 1
            df.iloc[row_idx, df.columns.get_loc("anomaly_type")] = atype
            injected += dur

    return df


def generate_radio_kpis(
    n_cells: int = 50,
    days: int = 14,
    freq: str = "15min",
    anomaly_rate: float = 0.02,
    seed: int = 42,
    start_date: str = "2026-03-02 00:00:00",
    train_days: int = 10,
) -> pd.DataFrame:
    """Generate simulated radio cell KPI data with labelled anomalies.

    Args:
        n_cells: Number of radio cells to simulate (default 50).
        days: Number of days to simulate (default 14).
        freq: Sampling interval string (default '15min').
        anomaly_rate: Approximate fraction of anomalous observations (~0.02).
        seed: Random seed for full reproducibility.
        start_date: Start timestamp (defaults to a Monday for clean weekly cycles).
        train_days: Boundary day used to stratify injected anomalies across train/test.

    Returns:
        DataFrame with columns: timestamp, cell_id, 7 KPI columns, is_anomaly, anomaly_type.
    """
    rng = np.random.default_rng(seed)
    steps_per_day = int(pd.Timedelta("1D") / pd.Timedelta(freq))
    steps_per_cell = days * steps_per_day
    timestamps = pd.date_range(start=start_date, periods=steps_per_cell, freq=freq)

    frames: list[pd.DataFrame] = []
    for i in range(n_cells):
        cell_id = f"CELL_{i + 1:03d}"
        load_scale = rng.uniform(0.68, 1.32)
        base_sinr = rng.uniform(13.0, 19.5)
        base_ho = rng.uniform(98.3, 99.5)
        base_dcr = rng.uniform(0.35, 0.90)
        phase_shift = rng.uniform(-0.6, 0.6)

        diurnal = _diurnal_weekly_curve(timestamps, phase_shift)
        load_noise = _ar1_noise(rng, steps_per_cell, phi=0.78, scale=0.055)
        demand = np.clip(diurnal * load_scale + load_noise, 0.12, 1.45)

        active_users = np.clip(
            130.0 * demand + rng.normal(0.0, 4.5, size=steps_per_cell),
            3.0,
            240.0,
        )
        prb_utilization_pct = np.clip(
            8.5 + 0.41 * active_users + _ar1_noise(rng, steps_per_cell, phi=0.65, scale=2.2),
            4.0,
            90.5,
        )
        avg_sinr_db = np.clip(
            base_sinr
            - 0.045 * prb_utilization_pct
            + _ar1_noise(rng, steps_per_cell, phi=0.72, scale=0.65),
            4.0,
            25.0,
        )
        traffic_gb = np.clip(
            0.030 * active_users * (0.68 + 0.024 * avg_sinr_db)
            + rng.normal(0.0, 0.12, size=steps_per_cell),
            0.05,
            None,
        )
        throughput_mbps = np.clip(
            (20.0 + 3.1 * avg_sinr_db) * (1.0 - 0.0068 * prb_utilization_pct)
            + rng.normal(0.0, 1.8, size=steps_per_cell),
            5.0,
            145.0,
        )
        drop_call_rate_pct = np.clip(
            base_dcr
            + 0.009 * np.maximum(prb_utilization_pct - 62.0, 0.0)
            + 0.055 * np.maximum(12.5 - avg_sinr_db, 0.0)
            + rng.normal(0.0, 0.12, size=steps_per_cell),
            0.05,
            4.2,
        )
        handover_success_pct = np.clip(
            base_ho
            - 0.015 * np.maximum(prb_utilization_pct - 68.0, 0.0)
            - 0.055 * np.maximum(11.0 - avg_sinr_db, 0.0)
            + rng.normal(0.0, 0.22, size=steps_per_cell),
            93.5,
            99.95,
        )

        frames.append(
            pd.DataFrame(
                {
                    "timestamp": timestamps,
                    "cell_id": cell_id,
                    "traffic_gb": np.round(traffic_gb, 4),
                    "active_users": np.round(active_users, 2),
                    "prb_utilization_pct": np.round(prb_utilization_pct, 2),
                    "drop_call_rate_pct": np.round(drop_call_rate_pct, 3),
                    "handover_success_pct": np.round(handover_success_pct, 3),
                    "avg_sinr_db": np.round(avg_sinr_db, 3),
                    "throughput_mbps": np.round(throughput_mbps, 2),
                }
            )
        )

    df = pd.concat(frames, ignore_index=True)
    df = _inject_anomalies(
        df=df,
        n_cells=n_cells,
        steps_per_cell=steps_per_cell,
        anomaly_rate=anomaly_rate,
        train_days=train_days,
        steps_per_day=steps_per_day,
        rng=rng,
    )
    return df


def load_radio_csv(csv_path: str | Path) -> pd.DataFrame:
    """Load and validate an external/public radio KPI CSV with the standard schema."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Radio KPI CSV not found: {path}")

    df = pd.read_csv(path)
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"CSV is missing required radio KPI columns: {missing}")

    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["cell_id"] = df["cell_id"].astype(str)
    for col in KPI_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    if "is_anomaly" not in df.columns:
        df["is_anomaly"] = 0
    else:
        df["is_anomaly"] = df["is_anomaly"].fillna(0).astype(int)

    if "anomaly_type" not in df.columns:
        df["anomaly_type"] = "normal"
    else:
        df["anomaly_type"] = df["anomaly_type"].fillna("normal").astype(str)

    df = df.sort_values(["cell_id", "timestamp"]).reset_index(drop=True)
    return df


def load_or_generate_kpis(
    csv_path: Optional[str | Path] = None,
    n_cells: int = 50,
    days: int = 14,
    anomaly_rate: float = 0.02,
    seed: int = 42,
) -> tuple[pd.DataFrame, str]:
    """Load real KPIs from --csv if provided, otherwise generate simulated KPIs."""
    if csv_path:
        return load_radio_csv(csv_path), f"csv:{csv_path}"
    df = generate_radio_kpis(
        n_cells=n_cells,
        days=days,
        anomaly_rate=anomaly_rate,
        seed=seed,
    )
    return df, f"simulated(cells={n_cells},days={days},seed={seed})"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate or validate Radio Network KPI data.")
    parser.add_argument("--cells", type=int, default=50, help="Number of cells (default: 50)")
    parser.add_argument("--days", type=int, default=14, help="Number of days (default: 14)")
    parser.add_argument(
        "--anomaly-rate", type=float, default=0.02, help="Target anomaly rate (default: 0.02)"
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument(
        "--csv", type=str, default=None, help="Optional path to real public CSV with same columns"
    )
    parser.add_argument(
        "--out",
        type=str,
        default="data/radio_kpis.csv",
        help="Output CSV path (default: data/radio_kpis.csv)",
    )
    args = parser.parse_args()

    df, source = load_or_generate_kpis(
        csv_path=args.csv,
        n_cells=args.cells,
        days=args.days,
        anomaly_rate=args.anomaly_rate,
        seed=args.seed,
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)

    anom_count = int(df["is_anomaly"].sum())
    print(f"Saved {len(df):,} rows from {source} to {out_path}")
    print(f"Anomalies: {anom_count:,} ({anom_count / len(df) * 100:.2f}%)")
    print(df.loc[df["is_anomaly"] == 1, "anomaly_type"].value_counts().to_string())


if __name__ == "__main__":
    main()
