"""Plain-English alert explanation engine with optional LLM (Gemini / AWS Bedrock)
and deterministic offline template fallback.

All explanations are strictly grounded in computed KPI facts (observed value,
train-fitted cell-hour baseline, delta/ratio, and timestamp).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any, Optional

import httpx
import pandas as pd
from loguru import logger

from app.radio.features import KPIContribution, RadioFeaturePipeline
from app.radio.simulate import ANOMALY_TYPES, KPI_COLUMNS

KPI_DISPLAY_NAMES: dict[str, tuple[str, str]] = {
    "traffic_gb": ("traffic", "GB"),
    "active_users": ("active users", "users"),
    "prb_utilization_pct": ("PRB utilization", "%"),
    "drop_call_rate_pct": ("drop call rate", "%"),
    "handover_success_pct": ("handover success", "%"),
    "avg_sinr_db": ("SINR", "dB"),
    "throughput_mbps": ("throughput", "Mbps"),
}

NEXT_CHECKS: dict[str, str] = {
    "outage": "Verify gNodeB/eNodeB cell administrative state, S1/NG backhaul link, and power/RRU alarms.",
    "congestion": "Check PRB load balancing, carrier aggregation activation, and MLB handover thresholds to neighboring sectors.",
    "interference": "Inspect UL/DL interference counters (RSSI/NI), PIM alarms, and neighboring cell PCI/antenna tilt conflicts.",
    "handover_failure": "Audit X2/Xn neighbor relations (ANR), handover hysteresis/TTT parameters, and target cell admission rejections.",
}


@dataclass
class AlertFacts:
    cell_id: str
    timestamp_iso: str
    time_hhmm: str
    anomaly_score: float
    observed: dict[str, float]
    baselines: dict[str, float]
    z_scores: dict[str, float]
    top_kpis: list[dict[str, Any]]
    facts_text: str


@dataclass
class AlertExplanation:
    explanation: str
    likely_cause: str
    next_check: str
    source: str  # "gemini", "bedrock", or "template"

    def to_dict(self) -> dict[str, Any]:
        return {
            "explanation": self.explanation,
            "likely_cause": self.likely_cause,
            "next_check": self.next_check,
            "explanation_source": self.source,
        }


def build_fact_summary(
    row: pd.Series | dict[str, Any],
    pipeline: RadioFeaturePipeline,
    anomaly_score: float,
    top_k: int = 3,
) -> AlertFacts:
    """Build a strictly factual numeric summary comparing observed KPIs to cell-hour normal."""
    ts = pd.to_datetime(row["timestamp"])
    cell_id = str(row["cell_id"])
    hour = int(ts.hour)

    observed: dict[str, float] = {}
    baselines: dict[str, float] = {}
    z_scores: dict[str, float] = {}
    for kpi in KPI_COLUMNS:
        val = float(row[kpi])
        base_mean, base_std = pipeline.get_baseline(cell_id, hour, kpi)
        observed[kpi] = val
        baselines[kpi] = base_mean
        z_scores[kpi] = (val - base_mean) / max(base_std, 1e-3)

    contribs: list[KPIContribution] = pipeline.top_contributing_kpis(row, top_k=top_k)
    top_dicts = [c.to_dict() for c in contribs]

    fact_lines = [
        f"Cell: {cell_id}",
        f"Time: {ts.strftime('%Y-%m-%d %H:%M')}",
        f"Anomaly Score: {anomaly_score:.3f}",
        "KPI Deviations vs normal for this cell & hour:",
    ]
    for c in contribs:
        label, unit = KPI_DISPLAY_NAMES[c.kpi]
        ratio_str = f" ({c.ratio:.1f}x normal)" if c.ratio is not None and c.ratio > 0.05 else ""
        fact_lines.append(
            f"- {label}: {c.value:.2f} {unit} vs normal {c.baseline:.2f} {unit} "
            f"(delta {c.delta:+.2f} {unit}{ratio_str}, z={c.z_score:+.1f})"
        )

    return AlertFacts(
        cell_id=cell_id,
        timestamp_iso=ts.isoformat(),
        time_hhmm=ts.strftime("%H:%M"),
        anomaly_score=float(anomaly_score),
        observed=observed,
        baselines=baselines,
        z_scores=z_scores,
        top_kpis=top_dicts,
        facts_text="\n".join(fact_lines),
    )


def classify_cause_from_facts(facts: AlertFacts) -> str:
    """Infer the most likely radio fault cause from KPI fact signatures."""
    obs = facts.observed
    base = facts.baselines
    z = facts.z_scores

    traffic_ratio = obs["traffic_gb"] / max(base["traffic_gb"], 1e-3)
    sinr_drop = base["avg_sinr_db"] - obs["avg_sinr_db"]
    ho_drop = base["handover_success_pct"] - obs["handover_success_pct"]
    tp_ratio = obs["throughput_mbps"] / max(base["throughput_mbps"], 1e-3)

    # 1. Outage signature: traffic & PRB collapsed near zero
    if (obs["traffic_gb"] < 0.25 or traffic_ratio < 0.15) and obs["prb_utilization_pct"] < 8.0:
        return "outage"

    # 2. Congestion signature: PRB saturated (>93%) and throughput degraded
    if obs["prb_utilization_pct"] >= 93.0 and (tp_ratio < 0.72 or z["throughput_mbps"] < -1.5):
        return "congestion"

    # 3. Interference signature: sharp SINR drop with elevated drop call rate
    if sinr_drop >= 4.5 and (z["drop_call_rate_pct"] >= 2.0 or obs["drop_call_rate_pct"] > base["drop_call_rate_pct"] * 2.0):
        return "interference"

    # 4. Handover failure signature: sharp drop in HO success while SINR/PRB aren't primary cause
    if ho_drop >= 5.5:
        return "handover_failure"

    # Weighted domain tie-breaker for borderline anomalies
    scores = {
        "outage": max(0.0, -z["traffic_gb"]) + max(0.0, -z["prb_utilization_pct"]) + (3.0 if traffic_ratio < 0.2 else 0.0),
        "congestion": max(0.0, z["prb_utilization_pct"]) + max(0.0, -z["throughput_mbps"]) + (3.0 if obs["prb_utilization_pct"] > 90 else 0.0),
        "interference": max(0.0, -z["avg_sinr_db"]) + max(0.0, z["drop_call_rate_pct"]),
        "handover_failure": max(0.0, -z["handover_success_pct"]) * 1.4,
    }
    return max(scores, key=scores.get)


def _format_kpi_phrase(kpi: str, facts: AlertFacts) -> str:
    """Format a single KPI movement phrase strictly from observed and baseline values."""
    val = facts.observed[kpi]
    base = facts.baselines[kpi]
    delta = val - base

    if kpi == "drop_call_rate_pct":
        ratio = val / max(base, 0.05)
        if ratio >= 1.5:
            return f"drop call rate {ratio:.1f}x normal ({val:.2f}%)"
        return f"drop call rate {delta:+.2f} pp ({val:.2f}%)"
    if kpi == "avg_sinr_db":
        direction = "down" if delta < 0 else "up"
        return f"SINR {direction} {abs(delta):.1f} dB ({val:.1f} dB)"
    if kpi == "prb_utilization_pct":
        return f"PRB utilization at {val:.1f}% (normal {base:.1f}%)"
    if kpi == "throughput_mbps":
        pct = ((val - base) / max(base, 1.0)) * 100.0
        return f"throughput {pct:+.0f}% ({val:.1f} Mbps)"
    if kpi == "handover_success_pct":
        return f"handover success down {abs(delta):.1f} pp to {val:.1f}%"
    if kpi == "traffic_gb":
        if val < 0.25:
            return f"traffic near zero ({val:.2f} GB vs {base:.2f} GB normal)"
        ratio = val / max(base, 0.05)
        return f"traffic {ratio:.1f}x normal ({val:.2f} GB)"
    if kpi == "active_users":
        ratio = val / max(base, 1.0)
        return f"active users {val:.0f} ({ratio:.1f}x normal)"
    return f"{kpi} at {val:.2f}"


def render_template_explanation(facts: AlertFacts) -> AlertExplanation:
    """Generate a concise, deterministic offline plain-English alert explanation."""
    cause = classify_cause_from_facts(facts)
    cause_kpis = {
        "outage": ["traffic_gb", "prb_utilization_pct", "active_users"],
        "congestion": ["prb_utilization_pct", "throughput_mbps"],
        "interference": ["drop_call_rate_pct", "avg_sinr_db"],
        "handover_failure": ["handover_success_pct", "drop_call_rate_pct"],
    }
    chosen = cause_kpis.get(cause, [item["kpi"] for item in facts.top_kpis[:2]])
    phrases = [_format_kpi_phrase(kpi, facts) for kpi in chosen[:2]]
    cause_label = cause.replace("_", " ")
    explanation = (
        f"Cell {facts.cell_id}: {phrases[0]} at {facts.time_hhmm}, {phrases[1]}. "
        f"Likely {cause_label}."
    )
    return AlertExplanation(
        explanation=explanation,
        likely_cause=cause,
        next_check=NEXT_CHECKS[cause],
        source="template",
    )


def _build_llm_prompt(facts: AlertFacts) -> str:
    return (
        "You are a telecom Radio Access Network (RAN) engineer assistant.\n"
        "Convert the alert facts below into a strict JSON object with keys:\n"
        '- "explanation": 1-2 concise plain-English sentences describing what happened.\n'
        '- "likely_cause": exactly one of ["outage", "congestion", "interference", "handover_failure"].\n'
        '- "next_check": 1 concise operational verification step for the RAN engineer.\n\n'
        "CRITICAL RULES:\n"
        "- Use ONLY the numbers and facts provided below.\n"
        "- Do NOT invent, guess, or extrapolate any numbers, metrics, or timestamps.\n"
        "- Return raw JSON only (no markdown fences).\n\n"
        f"ALERT FACTS:\n{facts.facts_text}"
    )


def _parse_llm_json(raw_text: str) -> Optional[dict[str, str]]:
    """Extract and validate JSON payload from an LLM response."""
    match = re.search(r"\{.*\}", raw_text, flags=re.DOTALL)
    if not match:
        return None
    try:
        payload = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None

    cause = str(payload.get("likely_cause", "")).strip().lower().replace(" ", "_")
    if cause not in ANOMALY_TYPES:
        return None
    explanation = str(payload.get("explanation", "")).strip()
    next_check = str(payload.get("next_check", "")).strip() or NEXT_CHECKS[cause]
    if not explanation:
        return None
    return {
        "explanation": explanation,
        "likely_cause": cause,
        "next_check": next_check,
    }


def _call_gemini(facts: AlertFacts, api_key: str, timeout: float = 12.0) -> Optional[AlertExplanation]:
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    body = {
        "contents": [{"parts": [{"text": _build_llm_prompt(facts)}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 220},
    }
    try:
        resp = httpx.post(url, json=body, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = _parse_llm_json(text)
        if parsed:
            return AlertExplanation(
                explanation=parsed["explanation"],
                likely_cause=parsed["likely_cause"],
                next_check=parsed["next_check"],
                source="gemini",
            )
    except Exception as exc:
        logger.warning(f"Gemini explanation fallback triggered: {exc}")
    return None


def _call_bedrock(facts: AlertFacts) -> Optional[AlertExplanation]:
    try:
        import boto3  # type: ignore[import-not-found]
    except ImportError:
        return None

    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION", "eu-north-1")
    model_id = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-haiku-20240307-v1:0")
    try:
        client = boto3.client("bedrock-runtime", region_name=region)
        response = client.converse(
            modelId=model_id,
            messages=[{"role": "user", "content": [{"text": _build_llm_prompt(facts)}]}],
            inferenceConfig={"temperature": 0.1, "maxTokens": 220},
        )
        text = response["output"]["message"]["content"][0]["text"]
        parsed = _parse_llm_json(text)
        if parsed:
            return AlertExplanation(
                explanation=parsed["explanation"],
                likely_cause=parsed["likely_cause"],
                next_check=parsed["next_check"],
                source="bedrock",
            )
    except Exception as exc:
        logger.warning(f"AWS Bedrock explanation fallback triggered: {exc}")
    return None


def explain_alert(
    facts: AlertFacts,
    use_llm: bool = True,
) -> AlertExplanation:
    """Explain an alert using Gemini or AWS Bedrock if configured, else template fallback."""
    if use_llm:
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if gemini_key:
            result = _call_gemini(facts, api_key=gemini_key)
            if result is not None:
                return result

        if os.getenv("AWS_ACCESS_KEY_ID") and os.getenv("AWS_SECRET_ACCESS_KEY"):
            result = _call_bedrock(facts)
            if result is not None:
                return result

    return render_template_explanation(facts)


def evaluate_cause_match(
    alerts_df: pd.DataFrame,
    pipeline: RadioFeaturePipeline,
    scores: list[float] | pd.Series,
    use_llm: bool = False,
    max_samples: Optional[int] = None,
) -> dict[str, Any]:
    """Measure how often the explainer's suggested cause matches injected `anomaly_type`."""
    if len(alerts_df) == 0:
        return {
            "mode": "template",
            "evaluated_alerts": 0,
            "matches": 0,
            "cause_match_rate": 0.0,
            "per_type_match_rate": {t: 0.0 for t in ANOMALY_TYPES},
        }

    subset = alerts_df.copy().reset_index(drop=True)
    scores_list = list(scores)
    if max_samples is not None and len(subset) > max_samples:
        subset = subset.iloc[:max_samples]
        scores_list = scores_list[:max_samples]

    matches = 0
    per_type_total: dict[str, int] = {t: 0 for t in ANOMALY_TYPES}
    per_type_hits: dict[str, int] = {t: 0 for t in ANOMALY_TYPES}
    sources_used: set[str] = set()

    for idx, row in subset.iterrows():
        actual = str(row.get("anomaly_type", "normal"))
        if actual not in ANOMALY_TYPES:
            continue
        facts = build_fact_summary(row, pipeline=pipeline, anomaly_score=float(scores_list[idx]))
        exp = explain_alert(facts, use_llm=use_llm)
        sources_used.add(exp.source)
        per_type_total[actual] += 1
        if exp.likely_cause == actual:
            matches += 1
            per_type_hits[actual] += 1

    evaluated = sum(per_type_total.values())
    per_type_rate = {
        t: (per_type_hits[t] / per_type_total[t]) if per_type_total[t] > 0 else 0.0
        for t in ANOMALY_TYPES
    }
    return {
        "mode": ",".join(sorted(sources_used)) if sources_used else "template",
        "evaluated_alerts": evaluated,
        "matches": matches,
        "cause_match_rate": (matches / evaluated) if evaluated > 0 else 0.0,
        "per_type_match_rate": per_type_rate,
    }
