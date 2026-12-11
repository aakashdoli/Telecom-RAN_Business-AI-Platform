"""Tests for app.radio.simulate (generator shapes, reproducibility, physics, CSV loader)."""

from pathlib import Path

import pandas as pd
import pytest

from app.radio.simulate import (
    ANOMALY_TYPES,
    KPI_COLUMNS,
    generate_radio_kpis,
    load_radio_csv,
)


def test_generator_shape_and_columns():
    df = generate_radio_kpis(n_cells=6, days=4, seed=42)
    assert len(df) == 6 * 4 * 96
    for col in ["timestamp", "cell_id", *KPI_COLUMNS, "is_anomaly", "anomaly_type"]:
        assert col in df.columns
    assert df["cell_id"].nunique() == 6


def test_generator_seed_reproducibility():
    df1 = generate_radio_kpis(n_cells=5, days=3, seed=123)
    df2 = generate_radio_kpis(n_cells=5, days=3, seed=123)
    pd.testing.assert_frame_equal(df1, df2)

    df3 = generate_radio_kpis(n_cells=5, days=3, seed=999)
    assert not df1["traffic_gb"].equals(df3["traffic_gb"])


def test_generator_anomaly_rate_and_types():
    df = generate_radio_kpis(n_cells=15, days=14, anomaly_rate=0.02, seed=42)
    rate = df["is_anomaly"].mean()
    assert 0.014 <= rate <= 0.026

    observed_types = set(df.loc[df["is_anomaly"] == 1, "anomaly_type"].unique())
    assert set(ANOMALY_TYPES).issubset(observed_types)
    assert (df.loc[df["is_anomaly"] == 0, "anomaly_type"] == "normal").all()


def test_generator_kpi_physical_consistency():
    df = generate_radio_kpis(n_cells=10, days=7, anomaly_rate=0.0, seed=42)
    # More users -> higher PRB utilization -> lower per-user throughput within a cell
    cell_df = df[df["cell_id"] == "CELL_001"]
    assert cell_df["active_users"].corr(cell_df["prb_utilization_pct"]) > 0.85
    assert cell_df["prb_utilization_pct"].corr(cell_df["throughput_mbps"]) < -0.50


def test_load_radio_csv_and_missing_columns(tmp_path: Path):
    df = generate_radio_kpis(n_cells=2, days=1, seed=7)
    csv_path = tmp_path / "public_kpis.csv"
    # Drop label columns to simulate an unlabeled public CSV
    df.drop(columns=["is_anomaly", "anomaly_type"]).to_csv(csv_path, index=False)

    loaded = load_radio_csv(csv_path)
    assert len(loaded) == len(df)
    assert (loaded["is_anomaly"] == 0).all()
    assert (loaded["anomaly_type"] == "normal").all()

    bad_path = tmp_path / "bad.csv"
    pd.DataFrame({"timestamp": ["2026-03-02"], "cell_id": ["CELL_001"]}).to_csv(
        bad_path, index=False
    )
    with pytest.raises(ValueError, match="missing required"):
        load_radio_csv(bad_path)
