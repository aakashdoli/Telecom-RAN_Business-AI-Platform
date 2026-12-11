"""Tests for app.radio.detectors (fit/predict/score and metric computation)."""

import numpy as np

from app.radio.detectors import (
    AutoencoderDetector,
    IsolationForestDetector,
    LOFDetector,
    RollingZScoreDetector,
    evaluate_predictions,
)
from app.radio.features import RadioFeaturePipeline, time_split
from app.radio.simulate import ANOMALY_TYPES, generate_radio_kpis


def test_all_detectors_fit_predict_on_small_dataset():
    df = generate_radio_kpis(n_cells=6, days=6, anomaly_rate=0.03, seed=42, train_days=4)
    train_df, test_df = time_split(df, train_days=4)

    pipe = RadioFeaturePipeline().fit(train_df)
    X_train = pipe.transform(train_df)
    X_test = pipe.transform(test_df, history_df=train_df)

    detectors = [
        RollingZScoreDetector(contamination=0.03),
        IsolationForestDetector(contamination=0.03, n_estimators=50, random_state=42),
        LOFDetector(contamination=0.03, n_neighbors=15, random_state=42),
        AutoencoderDetector(contamination=0.03, hidden_layer_sizes=(16, 6, 16), max_iter=50, random_state=42),
    ]

    y_true = test_df["is_anomaly"].to_numpy()
    types = test_df["anomaly_type"].to_numpy()

    for det in detectors:
        det.fit(X_train, feature_names=pipe.feature_names_)
        scores = det.score_samples(X_test)
        preds = det.predict(X_test)

        assert scores.shape == (len(X_test),)
        assert preds.shape == (len(X_test),)
        assert np.isfinite(scores).all()
        assert set(np.unique(preds)).issubset({0, 1})

        metrics = evaluate_predictions(y_true, preds, scores, types)
        assert 0.0 <= metrics["precision"] <= 1.0
        assert 0.0 <= metrics["recall"] <= 1.0
        assert 0.0 <= metrics["f1"] <= 1.0
        assert 0.0 <= metrics["pr_auc"] <= 1.0
        for atype in ANOMALY_TYPES:
            assert atype in metrics["per_type_recall"]
        # Detectors should genuinely beat random guessing (random PR-AUC ~ 0.03)
        assert metrics["pr_auc"] > 0.30
