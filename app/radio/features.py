"""Feature engineering and strict leak-free time splitting for Radio Network KPIs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from app.radio.simulate import KPI_COLUMNS

ROLL_1H_STEPS = 4       # 4 x 15-min = 1 hour
ROLL_24H_STEPS = 96     # 96 x 15-min = 24 hours
WEEK_STEPS = 7 * 96     # 672 x 15-min = 7 days

# Minimum std floors per KPI to avoid exploding z-scores on stable metrics
KPI_STD_FLOORS: dict[str, float] = {
    "traffic_gb": 0.15,
    "active_users": 3.0,
    "prb_utilization_pct": 2.0,
    "drop_call_rate_pct": 0.15,
    "handover_success_pct": 0.25,
    "avg_sinr_db": 0.6,
    "throughput_mbps": 2.0,
}


def time_split(df: pd.DataFrame, train_days: int = 10) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Chronologically split KPI data into first `train_days` train and remaining test.

    Guarantees zero temporal overlap: max(train.timestamp) < min(test.timestamp).
    """
    ordered = df.copy()
    ordered["timestamp"] = pd.to_datetime(ordered["timestamp"])
    start_ts = ordered["timestamp"].min()
    cutoff = start_ts + pd.Timedelta(days=train_days)

    train_df = ordered[ordered["timestamp"] < cutoff].sort_values(["cell_id", "timestamp"]).reset_index(drop=True)
    test_df = ordered[ordered["timestamp"] >= cutoff].sort_values(["cell_id", "timestamp"]).reset_index(drop=True)
    return train_df, test_df


@dataclass
class KPIContribution:
    kpi: str
    value: float
    baseline: float
    z_score: float
    ratio: Optional[float]
    delta: float
    direction: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "kpi": self.kpi,
            "value": round(self.value, 3),
            "baseline": round(self.baseline, 3),
            "z_score": round(self.z_score, 2),
            "ratio": round(self.ratio, 2) if self.ratio is not None else None,
            "delta": round(self.delta, 3),
            "direction": self.direction,
        }


class RadioFeaturePipeline:
    """Leak-free per-cell feature pipeline for 15-minute RAN KPIs.

    All baseline statistics (cell-hour means/stds), median imputation, and feature
    scaling are fitted exclusively on training data via `fit()`.
    """

    def __init__(self) -> None:
        self.feature_names_: list[str] = []
        self.z_feature_indices_: list[int] = []
        self.cell_hour_mean_: dict[tuple[str, int], dict[str, float]] = {}
        self.cell_hour_std_: dict[tuple[str, int], dict[str, float]] = {}
        self.cell_mean_: dict[str, dict[str, float]] = {}
        self.cell_std_: dict[str, dict[str, float]] = {}
        self.global_mean_: dict[str, float] = {}
        self.global_std_: dict[str, float] = {}
        self.imputer_: Optional[SimpleImputer] = None
        self.scaler_: Optional[StandardScaler] = None
        self._is_fitted: bool = False

    def _fit_baselines(self, train_df: pd.DataFrame) -> None:
        """Fit robust per-(cell, hour), per-cell, and global baselines on train only."""
        work = train_df.copy()
        work["timestamp"] = pd.to_datetime(work["timestamp"])
        work["_hour"] = work["timestamp"].dt.hour

        # Use median + MAD-derived robust std so training anomalies do not distort baselines
        for kpi in KPI_COLUMNS:
            floor = KPI_STD_FLOORS[kpi]
            med = float(work[kpi].median())
            mad = float(np.median(np.abs(work[kpi].to_numpy(dtype=float) - med)))
            rstd = max(1.4826 * mad, float(work[kpi].std(ddof=0) or 0.0) * 0.5, floor)
            self.global_mean_[kpi] = med
            self.global_std_[kpi] = rstd

        self.cell_mean_.clear()
        self.cell_std_.clear()
        for cell_id, grp in work.groupby("cell_id", sort=False):
            c_med: dict[str, float] = {}
            c_std: dict[str, float] = {}
            for kpi in KPI_COLUMNS:
                floor = KPI_STD_FLOORS[kpi]
                vals = grp[kpi].to_numpy(dtype=float)
                med = float(np.nanmedian(vals))
                mad = float(np.nanmedian(np.abs(vals - med)))
                c_med[kpi] = med
                c_std[kpi] = max(1.4826 * mad, floor)
            self.cell_mean_[str(cell_id)] = c_med
            self.cell_std_[str(cell_id)] = c_std

        self.cell_hour_mean_.clear()
        self.cell_hour_std_.clear()
        for (cell_id, hour), grp in work.groupby(["cell_id", "_hour"], sort=False):
            ch_med: dict[str, float] = {}
            ch_std: dict[str, float] = {}
            for kpi in KPI_COLUMNS:
                floor = KPI_STD_FLOORS[kpi]
                vals = grp[kpi].to_numpy(dtype=float)
                med = float(np.nanmedian(vals))
                mad = float(np.nanmedian(np.abs(vals - med)))
                ch_med[kpi] = med
                ch_std[kpi] = max(1.4826 * mad, floor)
            self.cell_hour_mean_[(str(cell_id), int(hour))] = ch_med
            self.cell_hour_std_[(str(cell_id), int(hour))] = ch_std

    def get_baseline(self, cell_id: str, hour: int, kpi: str) -> tuple[float, float]:
        """Return train-fitted (baseline_mean, baseline_std) for (cell_id, hour, kpi)."""
        key = (str(cell_id), int(hour))
        if key in self.cell_hour_mean_:
            return self.cell_hour_mean_[key][kpi], self.cell_hour_std_[key][kpi]
        if str(cell_id) in self.cell_mean_:
            return self.cell_mean_[str(cell_id)][kpi], self.cell_std_[str(cell_id)][kpi]
        return self.global_mean_[kpi], self.global_std_[kpi]

    def _build_raw_feature_frame(
        self,
        df: pd.DataFrame,
        history_df: Optional[pd.DataFrame] = None,
    ) -> pd.DataFrame:
        """Compute strictly causal per-cell rolling, weekly z-score, and ratio features."""
        target = df.copy()
        target["timestamp"] = pd.to_datetime(target["timestamp"])
        target["cell_id"] = target["cell_id"].astype(str)
        target["_orig_pos"] = np.arange(len(target))
        target["_is_target"] = True

        if history_df is not None and len(history_df) > 0:
            hist = history_df.copy()
            hist["timestamp"] = pd.to_datetime(hist["timestamp"])
            hist["cell_id"] = hist["cell_id"].astype(str)
            # Only keep strictly prior rows to guarantee causality
            min_target_ts = target["timestamp"].min()
            hist = hist[hist["timestamp"] < min_target_ts]
            hist["_orig_pos"] = -1
            hist["_is_target"] = False
            combined = pd.concat([hist, target], ignore_index=True)
        else:
            combined = target

        combined = combined.sort_values(["cell_id", "timestamp"]).reset_index(drop=True)
        hours = combined["timestamp"].dt.hour.to_numpy()
        cells = combined["cell_id"].to_numpy()

        feat: dict[str, np.ndarray] = {}

        # 1. Raw KPIs
        for kpi in KPI_COLUMNS:
            feat[kpi] = combined[kpi].to_numpy(dtype=float)

        # 2. Per-cell causal rolling stats (1h and 24h) & z-scores vs same hour last week
        grouped = combined.groupby("cell_id", sort=False)
        for kpi in KPI_COLUMNS:
            floor = KPI_STD_FLOORS[kpi]
            ch_mean = np.array(
                [self.get_baseline(c, h, kpi)[0] for c, h in zip(cells, hours)],
                dtype=float,
            )
            ch_std = np.array(
                [self.get_baseline(c, h, kpi)[1] for c, h in zip(cells, hours)],
                dtype=float,
            )

            # Strictly past-looking shift(1) prevents an anomaly from contaminating its own window
            shifted = grouped[kpi].shift(1)
            r1_mean = shifted.groupby(combined["cell_id"]).transform(
                lambda s: s.rolling(ROLL_1H_STEPS, min_periods=1).mean()
            )
            r1_std = shifted.groupby(combined["cell_id"]).transform(
                lambda s: s.rolling(ROLL_1H_STEPS, min_periods=2).std(ddof=0)
            )
            r24_mean = shifted.groupby(combined["cell_id"]).transform(
                lambda s: s.rolling(ROLL_24H_STEPS, min_periods=1).mean()
            )
            r24_std = shifted.groupby(combined["cell_id"]).transform(
                lambda s: s.rolling(ROLL_24H_STEPS, min_periods=2).std(ddof=0)
            )
            lag_week = grouped[kpi].shift(WEEK_STEPS)

            r1_mean_arr = np.where(np.isnan(r1_mean), ch_mean, r1_mean.to_numpy(dtype=float))
            r1_std_arr = np.where(
                np.isnan(r1_std), ch_std, np.maximum(r1_std.to_numpy(dtype=float), floor)
            )
            r24_mean_arr = np.where(np.isnan(r24_mean), ch_mean, r24_mean.to_numpy(dtype=float))
            r24_std_arr = np.where(
                np.isnan(r24_std), ch_std, np.maximum(r24_std.to_numpy(dtype=float), floor)
            )
            week_ref = np.where(np.isnan(lag_week), ch_mean, lag_week.to_numpy(dtype=float))

            vals = feat[kpi]
            feat[f"{kpi}_roll1h_mean"] = r1_mean_arr
            feat[f"{kpi}_roll1h_std"] = r1_std_arr
            feat[f"{kpi}_roll24h_mean"] = r24_mean_arr
            feat[f"{kpi}_roll24h_std"] = r24_std_arr

            # Z-scores: vs cell-hour train baseline, vs same hour last week, and vs recent 1h
            feat[f"{kpi}_z_cell_hour"] = np.clip((vals - ch_mean) / np.maximum(ch_std, floor), -15.0, 15.0)
            feat[f"{kpi}_z_weekly"] = np.clip((vals - week_ref) / np.maximum(ch_std, floor), -15.0, 15.0)
            feat[f"{kpi}_z_roll1h"] = np.clip(
                (vals - r1_mean_arr) / np.maximum(np.maximum(r1_std_arr, ch_std), floor),
                -15.0,
                15.0,
            )

        # 3. Domain ratios
        feat["throughput_per_user"] = feat["throughput_mbps"] / (feat["active_users"] + 1.0)
        feat["traffic_per_prb"] = feat["traffic_gb"] / (feat["prb_utilization_pct"] + 1.0)
        feat["prb_per_user"] = feat["prb_utilization_pct"] / (feat["active_users"] + 1.0)
        feat["sinr_to_dcr_ratio"] = feat["avg_sinr_db"] / (feat["drop_call_rate_pct"] + 0.5)
        feat["ho_failure_rate_pct"] = 100.0 - feat["handover_success_pct"]

        # 4. Cyclical time features
        hour_angle = 2.0 * np.pi * (
            combined["timestamp"].dt.hour.to_numpy(dtype=float)
            + combined["timestamp"].dt.minute.to_numpy(dtype=float) / 60.0
        ) / 24.0
        feat["hour_sin"] = np.sin(hour_angle)
        feat["hour_cos"] = np.cos(hour_angle)
        feat["is_weekend"] = (combined["timestamp"].dt.dayofweek.to_numpy() >= 5).astype(float)

        feat_df = pd.DataFrame(feat)
        feat_df["_orig_pos"] = combined["_orig_pos"].to_numpy()
        feat_df["_is_target"] = combined["_is_target"].to_numpy()

        # Slice strictly back to target rows in original row order
        target_feats = (
            feat_df[feat_df["_is_target"]]
            .sort_values("_orig_pos")
            .drop(columns=["_orig_pos", "_is_target"])
            .reset_index(drop=True)
        )
        return target_feats

    def fit(self, train_df: pd.DataFrame) -> "RadioFeaturePipeline":
        """Fit baseline statistics, imputer, and scaler strictly on `train_df`."""
        self._fit_baselines(train_df)
        raw_feats = self._build_raw_feature_frame(train_df, history_df=None)
        self.feature_names_ = list(raw_feats.columns)
        self.z_feature_indices_ = [
            idx
            for idx, col in enumerate(self.feature_names_)
            if col.endswith("_z_cell_hour") or col.endswith("_z_weekly")
        ]

        self.imputer_ = SimpleImputer(strategy="median")
        self.scaler_ = StandardScaler()

        X_imp = self.imputer_.fit_transform(raw_feats.to_numpy(dtype=float))
        self.scaler_.fit(X_imp)
        self._is_fitted = True
        return self

    def transform_unscaled(
        self,
        df: pd.DataFrame,
        history_df: Optional[pd.DataFrame] = None,
    ) -> pd.DataFrame:
        """Return unscaled engineered feature DataFrame using train-fitted baselines."""
        if not self._is_fitted:
            raise RuntimeError("RadioFeaturePipeline must be fitted before calling transform.")
        return self._build_raw_feature_frame(df, history_df=history_df)[self.feature_names_]

    def transform(
        self,
        df: pd.DataFrame,
        history_df: Optional[pd.DataFrame] = None,
    ) -> np.ndarray:
        """Transform KPI rows into scaled numpy feature matrix (no test leakage)."""
        if not self._is_fitted or self.imputer_ is None or self.scaler_ is None:
            raise RuntimeError("RadioFeaturePipeline must be fitted before calling transform.")
        raw_feats = self._build_raw_feature_frame(df, history_df=history_df)[self.feature_names_]
        X_imp = self.imputer_.transform(raw_feats.to_numpy(dtype=float))
        return self.scaler_.transform(X_imp)

    def fit_transform(self, train_df: pd.DataFrame) -> np.ndarray:
        """Fit pipeline on `train_df` and return its scaled feature matrix."""
        self.fit(train_df)
        return self.transform(train_df, history_df=None)

    def top_contributing_kpis(
        self,
        row: pd.Series | dict[str, Any],
        top_k: int = 3,
    ) -> list[KPIContribution]:
        """Rank KPIs by absolute z-score against the train-fitted cell-hour baseline."""
        if not self._is_fitted:
            raise RuntimeError("RadioFeaturePipeline must be fitted first.")
        ts = pd.to_datetime(row["timestamp"])
        cell_id = str(row["cell_id"])
        hour = int(ts.hour)

        contribs: list[KPIContribution] = []
        for kpi in KPI_COLUMNS:
            val = float(row[kpi])
            base_mean, base_std = self.get_baseline(cell_id, hour, kpi)
            delta = val - base_mean
            z = delta / max(base_std, KPI_STD_FLOORS[kpi])
            ratio = (val / base_mean) if abs(base_mean) > 1e-3 else None
            direction = "high" if delta >= 0 else "low"
            contribs.append(
                KPIContribution(
                    kpi=kpi,
                    value=val,
                    baseline=base_mean,
                    z_score=z,
                    ratio=ratio,
                    delta=delta,
                    direction=direction,
                )
            )
        contribs.sort(key=lambda c: abs(c.z_score), reverse=True)
        return contribs[:top_k]
