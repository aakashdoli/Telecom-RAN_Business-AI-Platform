"""Anomaly detectors and evaluation metrics for Radio Network KPIs.

Implements four unsupervised detectors sharing a unified interface:
  1. RollingZScoreDetector (statistical baseline using cell-hour & weekly z-scores)
  2. IsolationForestDetector (tree-based ensemble aligned with app/analytics/anomaly_detection.py)
  3. LOFDetector (Local Outlier Factor with novelty=True)
  4. AutoencoderDetector (scikit-learn MLPRegressor bottleneck reconstruction error)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.neighbors import LocalOutlierFactor
from sklearn.neural_network import MLPRegressor

from app.radio.simulate import ANOMALY_TYPES


class BaseRadioDetector(ABC):
    """Common interface for radio KPI anomaly detectors (higher score = more anomalous)."""

    name: str = "base"

    def __init__(self, contamination: float = 0.02) -> None:
        self.contamination = contamination
        self.threshold_: float = 0.0

    @abstractmethod
    def fit(self, X_train: np.ndarray, feature_names: Optional[list[str]] = None) -> "BaseRadioDetector":
        """Fit detector strictly on training features."""

    @abstractmethod
    def score_samples(self, X: np.ndarray) -> np.ndarray:
        """Return continuous anomaly score where higher values indicate stronger anomalies."""

    def predict(self, X: np.ndarray) -> np.ndarray:
        """Return binary anomaly predictions (1 = anomaly, 0 = normal)."""
        scores = self.score_samples(X)
        return (scores >= self.threshold_).astype(int)

    def get_params(self) -> dict[str, Any]:
        return {"contamination": self.contamination}


class RollingZScoreDetector(BaseRadioDetector):
    """Statistical baseline using maximum absolute standardized z-score across KPIs."""

    name = "rolling_zscore"

    def __init__(self, contamination: float = 0.02, z_threshold: Optional[float] = None) -> None:
        super().__init__(contamination=contamination)
        self.z_threshold = z_threshold
        self.z_indices_: Optional[list[int]] = None

    def fit(self, X_train: np.ndarray, feature_names: Optional[list[str]] = None) -> "RollingZScoreDetector":
        if feature_names:
            indices = [
                i
                for i, col in enumerate(feature_names)
                if col.endswith("_z_cell_hour") or col.endswith("_z_weekly") or col.endswith("_z_roll1h")
            ]
            self.z_indices_ = indices if indices else None
        else:
            self.z_indices_ = None

        train_scores = self.score_samples(X_train)
        if self.z_threshold is not None:
            self.threshold_ = float(self.z_threshold)
        else:
            self.threshold_ = float(np.quantile(train_scores, 1.0 - self.contamination))
        return self

    def score_samples(self, X: np.ndarray) -> np.ndarray:
        subset = X[:, self.z_indices_] if self.z_indices_ else X
        return np.max(np.abs(subset), axis=1)

    def get_params(self) -> dict[str, Any]:
        return {
            "contamination": self.contamination,
            "z_threshold": self.z_threshold if self.z_threshold is not None else "train_quantile",
            "calibrated_threshold": round(self.threshold_, 4),
        }


class IsolationForestDetector(BaseRadioDetector):
    """Isolation Forest detector following `app/analytics/anomaly_detection.py` conventions."""

    name = "isolation_forest"

    def __init__(
        self,
        contamination: float = 0.02,
        n_estimators: int = 200,
        max_samples: int | str = 512,
        random_state: int = 42,
    ) -> None:
        super().__init__(contamination=contamination)
        self.n_estimators = n_estimators
        self.max_samples = max_samples
        self.random_state = random_state
        self.model_: Optional[IsolationForest] = None

    def fit(self, X_train: np.ndarray, feature_names: Optional[list[str]] = None) -> "IsolationForestDetector":
        effective_max_samples = (
            min(self.max_samples, len(X_train))
            if isinstance(self.max_samples, int)
            else self.max_samples
        )
        self.model_ = IsolationForest(
            n_estimators=self.n_estimators,
            max_samples=effective_max_samples,
            contamination=self.contamination,
            random_state=self.random_state,
            n_jobs=-1,
        )
        self.model_.fit(X_train)
        train_scores = self.score_samples(X_train)
        self.threshold_ = float(np.quantile(train_scores, 1.0 - self.contamination))
        return self

    def score_samples(self, X: np.ndarray) -> np.ndarray:
        if self.model_ is None:
            raise RuntimeError("IsolationForestDetector must be fitted first.")
        # decision_function returns lower values for anomalies -> negate so higher = more anomalous
        return -self.model_.decision_function(X)

    def get_params(self) -> dict[str, Any]:
        return {
            "contamination": self.contamination,
            "n_estimators": self.n_estimators,
            "max_samples": self.max_samples,
            "random_state": self.random_state,
        }


class LOFDetector(BaseRadioDetector):
    """Local Outlier Factor detector in novelty mode (`novelty=True`)."""

    name = "lof_novelty"

    def __init__(
        self,
        contamination: float = 0.02,
        n_neighbors: int = 35,
        max_train_samples: int = 12000,
        random_state: int = 42,
    ) -> None:
        super().__init__(contamination=contamination)
        self.n_neighbors = n_neighbors
        self.max_train_samples = max_train_samples
        self.random_state = random_state
        self.model_: Optional[LocalOutlierFactor] = None
        self.feature_indices_: Optional[list[int]] = None

    def _select_features(self, X: np.ndarray) -> np.ndarray:
        return X[:, self.feature_indices_] if self.feature_indices_ else X

    def fit(self, X_train: np.ndarray, feature_names: Optional[list[str]] = None) -> "LOFDetector":
        # Prefer compact z-score + domain ratio features to avoid high-dim distance dilution
        if feature_names:
            compact = [
                i
                for i, col in enumerate(feature_names)
                if col.endswith("_z_cell_hour")
                or col.endswith("_z_weekly")
                or col in (
                    "throughput_per_user",
                    "traffic_per_prb",
                    "sinr_to_dcr_ratio",
                    "ho_failure_rate_pct",
                )
            ]
            self.feature_indices_ = compact if compact else None
        else:
            self.feature_indices_ = None

        X_sel = self._select_features(X_train)
        if len(X_sel) > self.max_train_samples:
            rng = np.random.default_rng(self.random_state)
            idx = rng.choice(len(X_sel), size=self.max_train_samples, replace=False)
            X_sub = X_sel[idx]
        else:
            X_sub = X_sel

        # LOF novelty=True assumes an inlier reference set; perform an unsupervised
        # radial trim on X_sub (no labels used) so clustered faults do not form dense neighborhoods.
        norms = np.linalg.norm(X_sub, axis=1)
        trim_cut = np.quantile(norms, max(0.5, 1.0 - min(0.15, self.contamination * 2.0)))
        inlier_mask = norms <= trim_cut
        X_inliers = X_sub[inlier_mask] if inlier_mask.sum() >= 20 else X_sub

        eff_neighbors = min(self.n_neighbors, max(5, len(X_inliers) - 1))
        self.model_ = LocalOutlierFactor(
            n_neighbors=eff_neighbors,
            contamination=self.contamination,
            novelty=True,
            n_jobs=-1,
        )
        self.model_.fit(X_inliers)
        # Calibrate threshold on full untrimmed training subset (using inlier-fitted model)
        train_scores = -self.model_.score_samples(X_sub)
        self.threshold_ = float(np.quantile(train_scores, 1.0 - self.contamination))
        return self

    def score_samples(self, X: np.ndarray) -> np.ndarray:
        if self.model_ is None:
            raise RuntimeError("LOFDetector must be fitted first.")
        X_sel = self._select_features(X)
        # score_samples matches negative_outlier_factor_ scale (lower = more anomalous)
        return -self.model_.score_samples(X_sel)

    def get_params(self) -> dict[str, Any]:
        return {
            "contamination": self.contamination,
            "n_neighbors": self.n_neighbors,
            "max_train_samples": self.max_train_samples,
            "random_state": self.random_state,
        }


class AutoencoderDetector(BaseRadioDetector):
    """Bottleneck MLP Autoencoder anomaly detector using MSE reconstruction error."""

    name = "mlp_autoencoder"

    def __init__(
        self,
        contamination: float = 0.02,
        hidden_layer_sizes: tuple[int, ...] = (24, 8, 24),
        max_iter: int = 80,
        random_state: int = 42,
    ) -> None:
        super().__init__(contamination=contamination)
        self.hidden_layer_sizes = hidden_layer_sizes
        self.max_iter = max_iter
        self.random_state = random_state
        self.model_: Optional[MLPRegressor] = None
        self.feature_indices_: Optional[list[int]] = None

    def _select_features(self, X: np.ndarray) -> np.ndarray:
        return X[:, self.feature_indices_] if self.feature_indices_ else X

    def fit(self, X_train: np.ndarray, feature_names: Optional[list[str]] = None) -> "AutoencoderDetector":
        if feature_names:
            compact = [
                i
                for i, col in enumerate(feature_names)
                if col.endswith("_z_cell_hour")
                or col.endswith("_z_weekly")
                or col in (
                    "throughput_per_user",
                    "traffic_per_prb",
                    "sinr_to_dcr_ratio",
                    "ho_failure_rate_pct",
                )
            ]
            self.feature_indices_ = compact if compact else None
        else:
            self.feature_indices_ = None

        X_sel = self._select_features(X_train)
        # Unsupervised radial norm trim so extreme train anomalies don't distort reconstruction manifold
        norms = np.linalg.norm(X_sel, axis=1)
        trim_cut = np.quantile(norms, max(0.5, 1.0 - min(0.15, self.contamination * 2.0)))
        X_inliers = X_sel[norms <= trim_cut] if (norms <= trim_cut).sum() >= 32 else X_sel

        self.model_ = MLPRegressor(
            hidden_layer_sizes=self.hidden_layer_sizes,
            activation="relu",
            solver="adam",
            alpha=1e-3,
            batch_size=min(256, max(16, len(X_inliers) // 4)),
            max_iter=self.max_iter,
            early_stopping=len(X_inliers) >= 200,
            n_iter_no_change=6,
            random_state=self.random_state,
        )
        self.model_.fit(X_inliers, X_inliers)
        # Calibrate threshold on full untrimmed training set
        train_scores = self.score_samples(X_train)
        self.threshold_ = float(np.quantile(train_scores, 1.0 - self.contamination))
        return self

    def score_samples(self, X: np.ndarray) -> np.ndarray:
        if self.model_ is None:
            raise RuntimeError("AutoencoderDetector must be fitted first.")
        X_sel = self._select_features(X)
        recon = self.model_.predict(X_sel)
        return np.mean((X_sel - recon) ** 2, axis=1)

    def get_params(self) -> dict[str, Any]:
        return {
            "contamination": self.contamination,
            "hidden_layer_sizes": str(self.hidden_layer_sizes),
            "max_iter": self.max_iter,
            "random_state": self.random_state,
        }


def build_default_detectors(contamination: float = 0.02, seed: int = 42) -> list[BaseRadioDetector]:
    """Return the four detectors compared in evaluation."""
    return [
        RollingZScoreDetector(contamination=contamination),
        IsolationForestDetector(contamination=contamination, random_state=seed),
        LOFDetector(contamination=contamination, random_state=seed),
        AutoencoderDetector(contamination=contamination, random_state=seed),
    ]


def evaluate_predictions(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    scores: np.ndarray,
    anomaly_types: pd.Series | np.ndarray,
) -> dict[str, Any]:
    """Compute precision, recall, F1, PR-AUC, ROC-AUC, confusion matrix, and per-type recall."""
    y_true_arr = np.asarray(y_true, dtype=int)
    y_pred_arr = np.asarray(y_pred, dtype=int)
    scores_arr = np.asarray(scores, dtype=float)
    types_arr = np.asarray(anomaly_types, dtype=str)

    precision = float(precision_score(y_true_arr, y_pred_arr, zero_division=0))
    recall = float(recall_score(y_true_arr, y_pred_arr, zero_division=0))
    f1 = float(f1_score(y_true_arr, y_pred_arr, zero_division=0))

    has_both_classes = len(np.unique(y_true_arr)) > 1
    pr_auc = float(average_precision_score(y_true_arr, scores_arr)) if has_both_classes else 0.0
    roc_auc = float(roc_auc_score(y_true_arr, scores_arr)) if has_both_classes else 0.0
    cm = confusion_matrix(y_true_arr, y_pred_arr, labels=[0, 1])

    per_type_recall: dict[str, Optional[float]] = {}
    for atype in ANOMALY_TYPES:
        mask = types_arr == atype
        if mask.any():
            per_type_recall[atype] = float(np.mean(y_pred_arr[mask] == 1))
        else:
            per_type_recall[atype] = None

    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "pr_auc": pr_auc,
        "roc_auc": roc_auc,
        "confusion_matrix": cm.tolist(),
        "per_type_recall": per_type_recall,
        "n_test": int(len(y_true_arr)),
        "n_true_anomalies": int(y_true_arr.sum()),
        "n_predicted_anomalies": int(y_pred_arr.sum()),
    }
