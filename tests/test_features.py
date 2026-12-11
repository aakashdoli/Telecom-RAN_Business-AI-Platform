"""Tests for app.radio.features (time split, engineered features, strict no-leakage)."""

import numpy as np

from app.radio.features import RadioFeaturePipeline, time_split
from app.radio.simulate import generate_radio_kpis


def test_time_split_chronological_and_disjoint():
    df = generate_radio_kpis(n_cells=4, days=14, seed=42)
    train_df, test_df = time_split(df, train_days=10)

    assert len(train_df) == 4 * 10 * 96
    assert len(test_df) == 4 * 4 * 96
    assert train_df["timestamp"].max() < test_df["timestamp"].min()


def test_feature_pipeline_no_test_leakage():
    df = generate_radio_kpis(n_cells=4, days=14, seed=42)
    train_df, test_df = time_split(df, train_days=10)

    pipe_a = RadioFeaturePipeline().fit(train_df)
    X_train_a = pipe_a.transform(train_df)

    # Corrupt test_df massively and re-fit on the exact same train_df
    corrupted_test = test_df.copy()
    corrupted_test["traffic_gb"] = 99999.0
    corrupted_test["avg_sinr_db"] = -500.0

    pipe_b = RadioFeaturePipeline().fit(train_df)
    X_train_b = pipe_b.transform(train_df)

    # Scaler parameters and train features must be bit-for-bit identical
    np.testing.assert_allclose(pipe_a.scaler_.mean_, pipe_b.scaler_.mean_, atol=1e-12)
    np.testing.assert_allclose(pipe_a.scaler_.scale_, pipe_b.scaler_.scale_, atol=1e-12)
    np.testing.assert_allclose(X_train_a, X_train_b, atol=1e-12)

    # Transforming test_df with history_df=train_df must not mutate scaler or baselines
    mean_before = pipe_a.scaler_.mean_.copy()
    X_test = pipe_a.transform(corrupted_test, history_df=train_df)
    assert X_test.shape == (len(corrupted_test), len(pipe_a.feature_names_))
    assert np.isfinite(X_test).all()
    np.testing.assert_allclose(pipe_a.scaler_.mean_, mean_before, atol=1e-12)


def test_expected_engineered_features_exist():
    df = generate_radio_kpis(n_cells=2, days=4, seed=42)
    train_df, test_df = time_split(df, train_days=3)
    pipe = RadioFeaturePipeline().fit(train_df)
    unscaled = pipe.transform_unscaled(test_df, history_df=train_df)

    for expected in [
        "traffic_gb_roll1h_mean",
        "traffic_gb_roll24h_std",
        "avg_sinr_db_z_weekly",
        "throughput_per_user",
        "traffic_per_prb",
    ]:
        assert expected in unscaled.columns
