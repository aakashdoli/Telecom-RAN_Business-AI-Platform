"""Public telecom RAN dataset adapters (auto-detect & map to canonical 7-KPI schema).

Supported public operator formats:
  1. Canonical 7-KPI schema (simulated or custom operator exports)
  2. Real 4G LTE 33-Cell OSS Dataset (`Time;CellName;PRBUsageUL;PRBUsageDL;...;Unusual`)
     from Kaggle / GitHub `mahmoudalbardan/NetworkPerformanceAnalysis` (36,904 real rows)
  3. Ericsson Outlier Nexus (`EON1-Cell-U`) 15-min ROP KPI tables (`Timestamp`, `A..J`)
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from app.radio.simulate import KPI_COLUMNS, REQUIRED_COLUMNS

PUBLIC_LTE_COLUMNS = {
    "Time",
    "CellName",
    "PRBUsageUL",
    "PRBUsageDL",
    "meanThr_DL",
    "meanThr_UL",
    "maxThr_DL",
    "meanUE_DL",
    "meanUE_UL",
}


def _read_csv_flexible(csv_path: str | Path) -> pd.DataFrame:
    """Read comma- or semicolon-delimited CSV cleanly."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"Radio KPI CSV not found: {path}")
    sample = path.read_text(encoding="utf-8", errors="ignore")[:2048]
    sep = ";" if sample.count(";") > sample.count(",") else ","
    return pd.read_csv(path, sep=sep)


def map_public_lte_33cells(raw: pd.DataFrame, start_date: str = "2026-03-01") -> pd.DataFrame:
    """Map the public 33-cell 4G LTE OSS dataset to the canonical 7-KPI schema.

    Notes on transparency:
      - Directly mapped from real OSS counters: `cell_id`, `prb_utilization_pct`,
        `active_users`, `throughput_mbps`, `traffic_gb` (Mbps * 900s / 8000), `is_anomaly`.
      - Derived proxy columns (not present in the 11-counter OSS table):
        `avg_sinr_db` (spectral efficiency proxy), `drop_call_rate_pct`, `handover_success_pct`.
    """
    df = raw.copy()
    df["CellName"] = df["CellName"].astype(str).str.strip()

    # Reconstruct sequential daily dates per (CellName, HH:MM) slot
    hm = df["Time"].astype(str).str.strip().str.split(":", expand=True)
    hours = pd.to_numeric(hm[0], errors="coerce").fillna(0).astype(int)
    minutes = pd.to_numeric(hm[1], errors="coerce").fillna(0).astype(int)
    df["_day_idx"] = df.groupby(["CellName", "Time"]).cumcount()
    base_dt = pd.Timestamp(start_date)
    df["timestamp"] = (
        base_dt
        + pd.to_timedelta(df["_day_idx"], unit="D")
        + pd.to_timedelta(hours, unit="h")
        + pd.to_timedelta(minutes, unit="m")
    )

    prb_dl = pd.to_numeric(df["PRBUsageDL"], errors="coerce").fillna(0.0)
    prb_ul = pd.to_numeric(df["PRBUsageUL"], errors="coerce").fillna(0.0)
    thr_dl = pd.to_numeric(df["meanThr_DL"], errors="coerce").fillna(0.0)
    thr_ul = pd.to_numeric(df["meanThr_UL"], errors="coerce").fillna(0.0)
    max_thr_dl = pd.to_numeric(df["maxThr_DL"], errors="coerce").fillna(0.0)
    ue_dl = pd.to_numeric(df["meanUE_DL"], errors="coerce").fillna(0.0)
    ue_ul = pd.to_numeric(df["meanUE_UL"], errors="coerce").fillna(0.0)

    if "maxUE_UL+DL" in df.columns:
        active_users = pd.to_numeric(df["maxUE_UL+DL"], errors="coerce").fillna(ue_dl + ue_ul)
    else:
        active_users = ue_dl + ue_ul

    prb_util = np.clip(np.maximum(prb_dl, prb_ul), 0.0, 100.0)
    # 15-min interval volume in GB: (Mbps * 900 seconds) / 8000 bits-to-GB
    traffic_gb = np.clip((thr_dl + thr_ul) * 900.0 / 8000.0, 0.0, None)
    throughput_mbps = np.clip(max_thr_dl, 0.0, None)

    # Spectral efficiency proxy (Mbps per PRB%) mapped to realistic SINR dB range
    spec_eff = thr_dl / (prb_dl + 0.5)
    avg_sinr_db = np.clip(10.0 + 4.5 * np.log1p(np.maximum(spec_eff, 0.0)), 2.0, 24.0)
    # Load/UL-stress proxies for DCR and HO success when not exported by OSS
    ul_stress = np.maximum(prb_ul - 25.0, 0.0) * 0.05
    drop_call_rate_pct = np.clip(0.5 + ul_stress + 0.015 * np.maximum(prb_util - 65.0, 0.0), 0.05, 25.0)
    handover_success_pct = np.clip(99.1 - 0.02 * np.maximum(prb_util - 60.0, 0.0) - ul_stress * 0.4, 80.0, 99.95)

    is_anom = (
        pd.to_numeric(df["Unusual"], errors="coerce").fillna(0).astype(int)
        if "Unusual" in df.columns
        else pd.Series(0, index=df.index, dtype=int)
    )
    anom_type = np.where(is_anom == 1, "unusual_activity", "normal")

    out = pd.DataFrame(
        {
            "timestamp": df["timestamp"],
            "cell_id": df["CellName"],
            "traffic_gb": np.round(traffic_gb, 4),
            "active_users": np.round(active_users, 2),
            "prb_utilization_pct": np.round(prb_util, 2),
            "drop_call_rate_pct": np.round(drop_call_rate_pct, 3),
            "handover_success_pct": np.round(handover_success_pct, 3),
            "avg_sinr_db": np.round(avg_sinr_db, 3),
            "throughput_mbps": np.round(throughput_mbps, 2),
            "is_anomaly": is_anom,
            "anomaly_type": anom_type,
        }
    )
    return out.sort_values(["cell_id", "timestamp"]).reset_index(drop=True)


def map_ericsson_eon(raw: pd.DataFrame, cell_id: str = "EON_CELL_01") -> pd.DataFrame:
    """Map an Ericsson Outlier Nexus (`EON1-Cell`) 15-min ROP table to canonical schema."""
    df = raw.copy()
    ts_col = "Timestamp" if "Timestamp" in df.columns else "timestamp"
    ts = pd.to_datetime(df[ts_col])

    def _col(name: str, default: float) -> np.ndarray:
        if name in df.columns:
            return pd.to_numeric(df[name], errors="coerce").fillna(default).to_numpy(dtype=float)
        return np.full(len(df), default, dtype=float)

    # Normalize EON lettered KPIs into realistic physical ranges while preserving anomaly spikes
    a = np.maximum(_col("A", 1.0), 0.0)
    b = np.maximum(_col("B", 50.0), 0.0)
    c = np.clip(_col("C", 45.0), 0.0, 100.0)
    d = np.clip(_col("D", 0.6), 0.0, 100.0)
    e = np.clip(_col("E", 98.8), 0.0, 100.0)
    f = np.clip(_col("F", 15.0), -10.0, 35.0)
    g = np.maximum(_col("G", 40.0), 0.0)

    label_cols = [col for col in df.columns if "label" in col.lower() or "anomaly" in col.lower()]
    if label_cols:
        any_anom = (df[label_cols].fillna(0).abs().sum(axis=1) > 0).astype(int)
    else:
        any_anom = pd.Series(0, index=df.index, dtype=int)

    out = pd.DataFrame(
        {
            "timestamp": ts,
            "cell_id": str(cell_id),
            "traffic_gb": np.round(a, 4),
            "active_users": np.round(b, 2),
            "prb_utilization_pct": np.round(c, 2),
            "drop_call_rate_pct": np.round(d, 3),
            "handover_success_pct": np.round(e, 3),
            "avg_sinr_db": np.round(f, 3),
            "throughput_mbps": np.round(g, 2),
            "is_anomaly": any_anom.to_numpy(dtype=int),
            "anomaly_type": np.where(any_anom == 1, "eon_anomaly", "normal"),
        }
    )
    return out.sort_values(["cell_id", "timestamp"]).reset_index(drop=True)


def load_public_or_canonical_csv(csv_path: str | Path) -> tuple[pd.DataFrame, str]:
    """Auto-detect public telecom CSV format (LTE 33-cell, Ericsson EON, or canonical) and load."""
    raw = _read_csv_flexible(csv_path)
    cols = set(raw.columns)

    if set(REQUIRED_COLUMNS).issubset(cols):
        df = raw.copy()
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        df["cell_id"] = df["cell_id"].astype(str)
        for col in KPI_COLUMNS:
            df[col] = pd.to_numeric(df[col], errors="coerce")
        df["is_anomaly"] = df["is_anomaly"].fillna(0).astype(int) if "is_anomaly" in df.columns else 0
        df["anomaly_type"] = (
            df["anomaly_type"].fillna("normal").astype(str) if "anomaly_type" in df.columns else "normal"
        )
        return df.sort_values(["cell_id", "timestamp"]).reset_index(drop=True), "canonical_csv"

    if PUBLIC_LTE_COLUMNS.issubset(cols):
        return map_public_lte_33cells(raw), "public_lte_4g_33cells"

    if ("Timestamp" in cols or "timestamp" in cols) and {"A", "B", "C"}.issubset(cols):
        return map_ericsson_eon(raw), "ericsson_eon"

    missing = [col for col in REQUIRED_COLUMNS if col not in cols]
    raise ValueError(
        f"CSV is missing required radio KPI columns: {missing}. "
        "Supported schemas: canonical 7-KPI CSV, public 4G LTE 33-cell OSS CSV, or Ericsson EON CSV."
    )
