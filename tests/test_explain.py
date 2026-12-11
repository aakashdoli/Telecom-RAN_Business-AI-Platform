"""Tests for app.radio.explain (offline template fallback, cause classification, mocked LLM)."""

from unittest.mock import MagicMock, patch

from app.radio.explain import (
    build_fact_summary,
    evaluate_cause_match,
    explain_alert,
)
from app.radio.features import RadioFeaturePipeline, time_split
from app.radio.simulate import ANOMALY_TYPES, generate_radio_kpis


def test_offline_template_fallback_and_cause_match():
    df = generate_radio_kpis(n_cells=8, days=8, anomaly_rate=0.03, seed=42, train_days=5)
    train_df, test_df = time_split(df, train_days=5)
    pipe = RadioFeaturePipeline().fit(train_df)

    test_anoms = test_df[test_df["is_anomaly"] == 1].reset_index(drop=True)
    assert len(test_anoms) > 0

    first_row = test_anoms.iloc[0]
    facts = build_fact_summary(first_row, pipeline=pipe, anomaly_score=4.5)
    exp = explain_alert(facts, use_llm=False)

    assert exp.source == "template"
    assert exp.likely_cause in ANOMALY_TYPES
    assert first_row["cell_id"] in exp.explanation
    assert len(exp.next_check) > 10

    eval_res = evaluate_cause_match(
        alerts_df=test_anoms,
        pipeline=pipe,
        scores=[4.5] * len(test_anoms),
        use_llm=False,
    )
    assert eval_res["evaluated_alerts"] == len(test_anoms)
    assert eval_res["cause_match_rate"] >= 0.85


def test_llm_gemini_path_and_fallback_on_error(monkeypatch):
    df = generate_radio_kpis(n_cells=3, days=4, anomaly_rate=0.03, seed=7, train_days=3)
    train_df, test_df = time_split(df, train_days=3)
    pipe = RadioFeaturePipeline().fit(train_df)
    row = test_df[test_df["is_anomaly"] == 1].iloc[0]
    facts = build_fact_summary(row, pipeline=pipe, anomaly_score=5.0)

    monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": (
                                '{"explanation": "Cell KPI deviated sharply from baseline.", '
                                '"likely_cause": "interference", '
                                '"next_check": "Inspect UL/DL interference counters."}'
                            )
                        }
                    ]
                }
            }
        ]
    }
    with patch("app.radio.explain.httpx.post", return_value=mock_resp):
        exp = explain_alert(facts, use_llm=True)
        assert exp.source == "gemini"
        assert exp.likely_cause == "interference"

    # If the API fails, must cleanly fall back to offline template
    with patch("app.radio.explain.httpx.post", side_effect=RuntimeError("network down")):
        exp_fb = explain_alert(facts, use_llm=True)
        assert exp_fb.source == "template"
        assert exp_fb.likely_cause in ANOMALY_TYPES
