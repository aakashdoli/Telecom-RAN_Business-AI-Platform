"""Tests for CPU-only hardware benchmarking (`app.radio.benchmark_hw`)."""

from pathlib import Path

from app.radio.benchmark_hw import run_hardware_benchmark


def test_hardware_benchmark_measures_all_four_detectors(tmp_path: Path):
    json_out = tmp_path / "hw.json"
    md_out = tmp_path / "hw.md"

    out = run_hardware_benchmark(
        n_cells=4,
        days=4,
        train_days=3,
        seed=42,
        n_warmup=1,
        n_repeats=3,
        report_json_path=json_out,
        report_md_path=md_out,
    )

    report = out["report"]
    assert report["environment"]["device"] == "CPU-only (no GPU)"
    assert report["pipeline_size_mb"] > 0.0
    assert len(report["results"]) == 4

    names = {r["model"] for r in report["results"]}
    assert names == {"rolling_zscore", "isolation_forest", "lof_novelty", "mlp_autoencoder"}

    for r in report["results"]:
        assert r["latency_50_p50_ms"] > 0.0
        assert r["latency_50_p95_ms"] >= r["latency_50_p50_ms"]
        assert r["latency_1000_p50_ms"] > 0.0
        assert r["latency_1000_p95_ms"] >= r["latency_1000_p50_ms"]
        assert r["model_size_mb"] > 0.0
        assert r["peak_mem_50_mb"] > 0.0
        assert r["peak_mem_1000_mb"] > 0.0

    assert json_out.exists()
    assert md_out.exists()
    md_text = md_out.read_text(encoding="utf-8")
    assert "CPU-Only Hardware Benchmark" in md_text
    assert "`lof_novelty`" in md_text
