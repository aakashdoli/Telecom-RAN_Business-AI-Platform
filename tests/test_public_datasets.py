"""Tests for public telecom operator dataset adapters (LTE 33-cell OSS & 15-min lettered ROP)."""

from pathlib import Path

from app.radio.public_datasets import load_public_or_canonical_csv
from app.radio.simulate import KPI_COLUMNS


def test_public_lte_33cells_semicolon_csv_adapter(tmp_path: Path):
    csv_file = tmp_path / "lte_33.csv"
    csv_file.write_text(
        "Time;CellName;PRBUsageUL;PRBUsageDL;meanThr_DL;meanThr_UL;maxThr_DL;maxThr_UL;meanUE_DL;meanUE_UL;maxUE_DL;maxUE_UL;maxUE_UL+DL;Unusual\n"
        "10:45;3BLTE;12.38;1.40;0.39;0.04;16.65;0.68;1.12;1.04;5;3;8;1\n"
        "11:00;3BLTE;8.10;1.10;0.55;0.05;22.40;0.75;1.20;1.05;4;2;6;0\n",
        encoding="utf-8",
    )
    df, fmt = load_public_or_canonical_csv(csv_file)
    assert fmt == "public_lte_4g_33cells"
    assert len(df) == 2
    assert set(KPI_COLUMNS).issubset(df.columns)
    assert df["cell_id"].iloc[0] == "3BLTE"
    assert df["is_anomaly"].sum() == 1


def test_rop_lettered_kpis_csv_adapter(tmp_path: Path):
    csv_file = tmp_path / "rop_lettered.csv"
    csv_file.write_text(
        "Timestamp,A,B,C,D,E,F,G,label_A\n"
        "2026-03-01 00:00:00,2.5,60,42.0,0.5,98.8,15.5,48.0,0\n"
        "2026-03-01 00:15:00,0.01,1,1.2,22.0,65.0,15.0,0.4,-1\n",
        encoding="utf-8",
    )
    df, fmt = load_public_or_canonical_csv(csv_file)
    assert fmt == "rop_lettered_kpis"
    assert len(df) == 2
    assert df["is_anomaly"].tolist() == [0, 1]
    assert df["anomaly_type"].tolist() == ["normal", "rop_anomaly"]
