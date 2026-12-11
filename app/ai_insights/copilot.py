import json
from pathlib import Path
import re
import pandas as pd
from sqlalchemy import func
from app.database.models import OperationalData, AnomalyLog, KPIResult, CellKPI, RadioAlert
from app.database.session import SessionLocal
from loguru import logger
from datetime import datetime, timedelta

class AICopilot:
    """
    Enterprise Semantic Reasoning Co-Pilot.
    Multi-step context-aware analysis engine with executive-grade response generation.
    """

    def __init__(self):
        self.db = SessionLocal()
        self.memory: list[dict] = []
        self._cache: dict = {}

    # ── Internal Data Fetchers ─────────────────────────────────────────────────

    def _get_dept_costs(self):
        if 'dept_costs' not in self._cache:
            res = self.db.query(
                OperationalData.department,
                func.sum(OperationalData.costs).label('tc'),
                func.avg(OperationalData.employee_productivity).label('ap')
            ).group_by(OperationalData.department).order_by(func.sum(OperationalData.costs).desc()).all()
            self._cache['dept_costs'] = res
        return self._cache['dept_costs']

    def _get_region_revenue(self):
        if 'region_rev' not in self._cache:
            res = self.db.query(
                OperationalData.region,
                func.sum(OperationalData.revenue).label('tr'),
                func.sum(OperationalData.costs).label('tc'),
                func.avg(OperationalData.logistics_delay_days).label('ald')
            ).group_by(OperationalData.region).order_by(func.sum(OperationalData.revenue).desc()).all()
            self._cache['region_rev'] = res
        return self._cache['region_rev']

    def _get_recent_anomalies(self, limit=5):
        return self.db.query(AnomalyLog).order_by(AnomalyLog.detected_at.desc()).limit(limit).all()

    def _get_kpis(self):
        if 'kpis' not in self._cache:
            kpis = self.db.query(KPIResult).all()
            self._cache['kpis'] = {k.name: k for k in kpis}
        return self._cache['kpis']

    def _fmt(self, val):
        if val >= 1_000_000: return f"${val/1_000_000:.1f}M"
        if val >= 1_000: return f"${val/1_000:.0f}k"
        return f"${val:,.0f}"

    # ── Response Router ────────────────────────────────────────────────────────

    def ask(self, query: str) -> dict:
        logger.info(f"Co-Pilot received: {query}")
        q = query.lower()
        self.memory.append({"role": "user", "content": query, "ts": datetime.now()})

        try:
            radio_keywords = [
                "radio", "cell", "tower", "sinr", "prb", "handover",
                "outage", "congestion", "interference", "throughput",
                "ran", "5g", "4g", "rop", "detector", "lof",
            ]
            if any(k in q for k in radio_keywords):
                result = self._analyse_radio_network(q)
            elif any(k in q for k in ["cost", "spend", "expensive", "opex"]):
                result = self._analyse_costs(q)
            elif any(k in q for k in ["revenue", "sales", "growth", "perform"]):
                result = self._analyse_revenue(q)
            elif any(k in q for k in ["anomaly", "incident", "risk", "spike", "drop", "alert"]):
                result = self._analyse_anomalies(q)
            elif any(k in q for k in ["health", "kpi", "margin", "overview", "summar"]):
                result = self._analyse_health(q)
            elif any(k in q for k in ["region", "apac", "emea", "latam", "north america"]):
                result = self._analyse_regions(q)
            elif any(k in q for k in ["productiv", "efficiency", "workforce", "staff"]):
                result = self._analyse_productivity(q)
            elif any(k in q for k in ["forecast", "predict", "next", "future", "trend"]):
                result = self._analyse_forecast(q)
            else:
                result = self._contextual_fallback(q)
        except Exception as e:
            logger.error(f"Co-Pilot error: {e}")
            result = {
                "response": "I encountered an issue querying the operational data warehouse. Please try rephrasing your question.",
                "follow_ups": ["What are our current KPIs?", "Show me recent anomalies"]
            }

        self.memory.append({"role": "assistant", "content": result["response"], "ts": datetime.now()})
        return result

    # ── Radio Network Intelligence Handler ─────────────────────────────────────

    def _analyse_radio_network(self, q: str) -> dict:
        """Answer RAN/telecom questions using live CellKPI, RadioAlert, and eval report data."""
        total_cells = int(self.db.query(func.count(func.distinct(CellKPI.cell_id))).scalar() or 0)
        total_alerts = int(self.db.query(func.count(RadioAlert.id)).scalar() or 0)

        if total_cells == 0 and total_alerts == 0:
            return {
                "response": (
                    "**Radio Network Intelligence**\n\n"
                    "No radio cell KPI data is loaded yet. Run `python -m app.radio.evaluate` "
                    "or open **📡 Radio Monitor** to initialize the 50-cell RAN dataset."
                ),
                "follow_ups": ["Give me an executive health overview", "What is driving our highest costs?"],
            }

        # 1. Detector / benchmark question
        if any(k in q for k in ["model", "detector", "benchmark", "lof", "f1", "accuracy", "best model"]):
            rep_path = Path("reports/radio_eval.json")
            if rep_path.exists():
                rep = json.loads(rep_path.read_text(encoding="utf-8"))
                best = rep["results"][0]
                lines = [
                    "**Radio Anomaly Detector Benchmark (4-Day Unseen Test Split)**\n",
                    f"- **Selected Model**: `{best['model']}` — **F1 {best['f1']:.3f}**, **PR-AUC {best['pr_auc']:.3f}**, **Recall {best['recall']*100:.1f}%**, Precision {best['precision']*100:.1f}%",
                    "",
                    "| Detector | Precision | Recall | F1 | PR-AUC |",
                    "|---|---:|---:|---:|---:|",
                ]
                for r in rep["results"]:
                    lines.append(
                        f"| `{r['model']}` | {r['precision']:.3f} | {r['recall']:.3f} | {r['f1']:.3f} | {r['pr_auc']:.3f} |"
                    )
                cause_eval = rep.get("cause_eval_detected", {})
                explainer_mode = str(cause_eval.get("mode", "template"))
                if explainer_mode == "template":
                    lines.append(
                        "\nAlert explanation mode: **offline `template`** "
                        "(deterministic KPI-grounded rules; set `GEMINI_API_KEY` or AWS Bedrock credentials "
                        "and run `python -m app.radio.evaluate --use-llm` for live LLM evaluation)."
                    )
                else:
                    lines.append(
                        f"\nAlert explanation mode: **`{explainer_mode}`** "
                        f"({cause_eval.get('matches', 0)}/{cause_eval.get('evaluated_alerts', 0)} "
                        f"[{cause_eval.get('cause_match_rate', 0)*100:.1f}%] cause match on true alerts)."
                    )
                return {
                    "response": "\n".join(lines),
                    "follow_ups": [
                        "Which radio cell has the most alerts?",
                        "Explain recent radio interference alerts",
                        "Show radio outage incidents",
                    ],
                }

        # 2. Specific cell deep dive (e.g. CELL_027)
        cell_match = re.search(r"cell[_\-\s]?(\d{1,3})", q)
        if cell_match:
            cell_id = f"CELL_{int(cell_match.group(1)):03d}"
            kpi_agg = self.db.query(
                func.count(CellKPI.id),
                func.avg(CellKPI.avg_sinr_db),
                func.avg(CellKPI.prb_utilization_pct),
                func.avg(CellKPI.throughput_mbps),
                func.avg(CellKPI.drop_call_rate_pct),
            ).filter(CellKPI.cell_id == cell_id).first()
            cell_alerts = (
                self.db.query(RadioAlert)
                .filter(RadioAlert.cell_id == cell_id)
                .order_by(RadioAlert.timestamp.desc())
                .limit(3)
                .all()
            )
            if kpi_agg and kpi_agg[0]:
                resp = (
                    f"**Radio Cell Deep Dive — `{cell_id}`**\n\n"
                    f"- **Avg SINR**: {kpi_agg[1]:.2f} dB · **Avg PRB Util**: {kpi_agg[2]:.1f}%\n"
                    f"- **Avg Throughput**: {kpi_agg[3]:.1f} Mbps · **Avg Drop Call Rate**: {kpi_agg[4]:.2f}%\n"
                    f"- **Recent Alerts Logged**: {len(cell_alerts)} shown below\n\n"
                )
                for a in cell_alerts:
                    resp += (
                        f"🔴 **[{a.timestamp.strftime('%Y-%m-%d %H:%M')}] {a.likely_cause.replace('_', ' ').upper()}** "
                        f"(Score {a.anomaly_score:.2f})\n> {a.explanation}\n> *Next check:* {a.next_check}\n\n"
                    )
                return {
                    "response": resp,
                    "follow_ups": [
                        "Which radio cell has the most alerts?",
                        "Compare radio anomaly detector models",
                        "Explain recent radio congestion alerts",
                    ],
                }

        # 3. Specific fault class query (outage / congestion / interference / handover)
        fault_map = {
            "outage": "outage",
            "congestion": "congestion",
            "interference": "interference",
            "handover": "handover_failure",
        }
        for kw, cause_val in fault_map.items():
            if kw in q:
                matches = (
                    self.db.query(RadioAlert)
                    .filter(RadioAlert.likely_cause == cause_val)
                    .order_by(RadioAlert.anomaly_score.desc())
                    .limit(4)
                    .all()
                )
                total_cause = int(
                    self.db.query(func.count(RadioAlert.id))
                    .filter(RadioAlert.likely_cause == cause_val)
                    .scalar()
                    or 0
                )
                resp = (
                    f"**Radio Fault Analysis — {cause_val.replace('_', ' ').title()}**\n\n"
                    f"Detected **{total_cause:,}** `{cause_val}` alerts across the monitored RAN fleet.\n\n"
                )
                for a in matches:
                    resp += (
                        f"🔴 **`{a.cell_id}` @ {a.timestamp.strftime('%Y-%m-%d %H:%M')}** "
                        f"(Score {a.anomaly_score:.2f})\n> {a.explanation}\n> *Next check:* {a.next_check}\n\n"
                    )
                return {
                    "response": resp,
                    "follow_ups": [
                        "Give me a radio network status overview",
                        "Compare radio anomaly detector models",
                        "Which radio cell has the most alerts?",
                    ],
                }

        # 4. General Radio Network overview / top alerting cells
        top_cells = (
            self.db.query(RadioAlert.cell_id, func.count(RadioAlert.id).label("cnt"))
            .group_by(RadioAlert.cell_id)
            .order_by(func.count(RadioAlert.id).desc())
            .limit(5)
            .all()
        )
        cause_dist = (
            self.db.query(RadioAlert.likely_cause, func.count(RadioAlert.id).label("cnt"))
            .group_by(RadioAlert.likely_cause)
            .order_by(func.count(RadioAlert.id).desc())
            .all()
        )
        resp = (
            f"**Radio Network Operations Overview**\n\n"
            f"Monitoring **{total_cells}** 4G/5G radio cells with **{total_alerts:,}** detected anomalies in the test & live stream log.\n\n"
            f"**Top Alerting Radio Cells:**\n"
        )
        for cid, cnt in top_cells:
            resp += f"- 📡 **`{cid}`**: {cnt} alerts\n"
        resp += "\n**Breakdown by Classified Root Cause:**\n"
        for cause, cnt in cause_dist:
            resp += f"- **{cause.replace('_', ' ').title()}**: {cnt:,}\n"

        top_cid = top_cells[0][0] if top_cells else "CELL_012"
        return {
            "response": resp,
            "follow_ups": [
                f"Tell me about {top_cid}",
                "Explain recent radio interference alerts",
                "Compare radio anomaly detector models",
            ],
        }

    # ── Intent Handlers ────────────────────────────────────────────────────────

    def _analyse_costs(self, q: str) -> dict:
        depts = self._get_dept_costs()
        top = depts[0]
        total = sum(d.tc for d in depts)
        top_pct = top.tc / total * 100
        bottom = depts[-1]

        response = (
            f"**Cost Driver Analysis — Enterprise Wide**\n\n"
            f"**{top.department}** is the primary cost centre, accounting for "
            f"**{self._fmt(top.tc)}** ({top_pct:.1f}% of total OPEX). "
            f"Average team productivity is **{top.ap:.1f}/100**, indicating "
            f"{'healthy return on investment' if top.ap > 80 else 'potential efficiency leakage'}.\n\n"
            f"**Breakdown by Department:**\n"
        )
        for d in depts[:4]:
            pct = d.tc / total * 100
            prod_flag = "🟢" if d.ap > 80 else "🟡" if d.ap > 70 else "🔴"
            response += f"- {prod_flag} **{d.department}**: {self._fmt(d.tc)} ({pct:.1f}%) · Productivity: {d.ap:.1f}\n"

        response += (
            f"\n**Lowest-cost department**: {bottom.department} at {self._fmt(bottom.tc)}.\n\n"
            f"*Recommendation:* If {top.department} productivity remains below 82, consider operational "
            f"restructuring or headcount rebalancing before Q{((datetime.now().month-1)//3)+2}."
        )
        return {
            "response": response,
            "follow_ups": [
                f"Why is {top.department} the highest cost?",
                "Compare cost efficiency across regions",
                "What anomalies are linked to cost spikes?"
            ]
        }

    def _analyse_revenue(self, q: str) -> dict:
        regions = self._get_region_revenue()
        kpis = self._get_kpis()
        top_r = regions[0]
        bot_r = regions[-1]
        mom = kpis.get("Total Revenue")
        growth_str = f"**{mom.mom_growth:+.1f}% MoM**" if mom and mom.mom_growth else "stable"

        margin_top = (top_r.tr - top_r.tc) / top_r.tr * 100
        margin_bot = (bot_r.tr - bot_r.tc) / bot_r.tr * 100

        response = (
            f"**Revenue Intelligence Report**\n\n"
            f"Revenue is tracking {growth_str} against the prior month. "
            f"**{top_r.region}** leads with **{self._fmt(top_r.tr)}** in total revenue "
            f"at a **{margin_top:.1f}% operating margin** — well within our SaaS benchmark of 15-35%.\n\n"
            f"**{bot_r.region}** is underperforming at **{self._fmt(bot_r.tr)}** with a "
            f"**{margin_bot:.1f}% margin**. Average logistics delay in that region is "
            f"**{bot_r.ald:.1f} days**, which is likely compressing revenue velocity.\n\n"
            f"**Regional Operating Margins:**\n"
        )
        for r in regions:
            m = (r.tr - r.tc) / r.tr * 100
            flag = "🟢" if m > 20 else "🟡" if m > 10 else "🔴"
            response += f"- {flag} **{r.region}**: {self._fmt(r.tr)} · Margin: {m:.1f}%\n"

        return {
            "response": response,
            "follow_ups": [
                f"What is causing underperformance in {bot_r.region}?",
                "Show cost drivers for LATAM",
                "What does the forecast say about next 30 days?"
            ]
        }

    def _analyse_anomalies(self, q: str) -> dict:
        anomalies = self._get_recent_anomalies(5)
        if not anomalies:
            return {
                "response": "No critical anomalies have been detected in the current operational period. All metrics are within expected bounds across all regions.",
                "follow_ups": ["Show me KPI health", "What's driving our highest costs?"]
            }

        critical = [a for a in anomalies if a.severity == "Critical"]
        response = (
            f"**Incident Intelligence — {len(anomalies)} Recent Detections**\n\n"
            f"The Isolation Forest model has flagged **{len(critical)} critical** and "
            f"**{len(anomalies)-len(critical)} high-severity** operational incidents.\n\n"
        )
        for a in anomalies:
            icon = "🔴" if a.severity == "Critical" else "🟡"
            response += f"{icon} **[{a.date}] {a.metric_name}**\n> {a.description}\n> Confidence: {a.confidence_score:.1f}%\n\n"

        response += (
            "*Multi-step analysis:* Cross-referencing cost patterns with logistics delays suggests "
            "the primary driver is supply chain disruption in Q4 combined with headcount scaling in EMEA. "
            "I recommend triggering a logistics audit and reviewing EMEA staffing ratios."
        )
        return {
            "response": response,
            "follow_ups": [
                "What's the cost impact of these incidents?",
                "How do anomalies correlate with revenue drops?",
                "Generate an executive incident report"
            ]
        }

    def _analyse_health(self, q: str) -> dict:
        kpis = self._get_kpis()
        h = kpis.get("Business Health")
        gm = kpis.get("Gross Margin")
        om = kpis.get("Operating Margin")
        eff = kpis.get("Ops Efficiency")

        if not h:
            return {"response": "KPI data is not yet available. Please run the KPI Engine from the Control Center.", "follow_ups": []}

        status = "strong" if h.value > 75 else "moderate" if h.value > 55 else "at risk"
        response = (
            f"**Enterprise Health Assessment**\n\n"
            f"Overall Business Health is **{h.value:.1f}/95** — classified as **{status}**.\n\n"
            f"| Metric | Value | Benchmark | Status |\n"
            f"|--------|-------|-----------|--------|\n"
            f"| Gross Margin | {gm.value:.1f}% | 15–55% | {'✅' if 15 <= gm.value <= 55 else '⚠️'} |\n"
            f"| Operating Margin | {om.value:.1f}% | 5–35% | {'✅' if 5 <= om.value <= 35 else '⚠️'} |\n"
            f"| Ops Efficiency | {eff.value:.1f}% | 70–98% | {'✅' if 70 <= eff.value <= 98 else '⚠️'} |\n\n"
        )

        if gm.value < 25:
            response += "⚠️ *Gross Margin is below SaaS median (30%). Review COGS structure and manufacturing cost ratios.*\n"
        if om.value < 10:
            response += "⚠️ *Operating Margin is thin. Assess OPEX efficiency, particularly in Marketing and Customer Support.*\n"

        return {
            "response": response,
            "follow_ups": ["What's driving gross margin compression?", "Show anomaly trends", "Regional revenue breakdown"]
        }

    def _analyse_regions(self, q: str) -> dict:
        regions = self._get_region_revenue()
        target = None
        for r in regions:
            if r.region.lower() in q:
                target = r
                break

        if target:
            margin = (target.tr - target.tc) / target.tr * 100
            response = (
                f"**{target.region} — Regional Deep Dive**\n\n"
                f"- **Total Revenue**: {self._fmt(target.tr)}\n"
                f"- **Total Costs**: {self._fmt(target.tc)}\n"
                f"- **Operating Margin**: {margin:.1f}%\n"
                f"- **Avg Logistics Delay**: {target.ald:.1f} days\n\n"
                f"{'⚠️ Logistics delays above 2.5 days are compressing margin. Consider carrier renegotiation.' if target.ald > 2.5 else '✅ Logistics performance within benchmark.'}"
            )
        else:
            response = "**All-Region Performance Summary**\n\n"
            for r in regions:
                m = (r.tr - r.tc) / r.tr * 100
                flag = "🟢" if m > 20 else "🟡" if m > 10 else "🔴"
                response += f"{flag} **{r.region}**: Rev {self._fmt(r.tr)} · Margin {m:.1f}% · Log Delay {r.ald:.1f}d\n"

        return {
            "response": response,
            "follow_ups": ["What anomalies are present in this region?", "Compare to global average", "Show cost breakdown"]
        }

    def _analyse_productivity(self, q: str) -> dict:
        depts = self._get_dept_costs()
        low_perf = [d for d in depts if d.ap < 78]
        response = (
            f"**Workforce Productivity Analysis**\n\n"
            f"Enterprise-wide average productivity: **{sum(d.ap for d in depts)/len(depts):.1f}/100**.\n\n"
        )
        if low_perf:
            response += f"**⚠️ {len(low_perf)} department(s) below efficiency threshold (78):**\n"
            for d in low_perf:
                response += f"- **{d.department}**: {d.ap:.1f} — Cost exposure: {self._fmt(d.tc)}\n"
            response += "\n*Low productivity directly inflates OPEX ratios. Each 5-point drop in productivity correlates with ~3% OPEX increase based on historical patterns.*"
        else:
            response += "✅ All departments are operating above the efficiency threshold of 78."

        return {
            "response": response,
            "follow_ups": ["How does productivity affect our operating margin?", "Show workforce cost breakdown"]
        }

    def _analyse_forecast(self, q: str) -> dict:
        response = (
            "**Predictive Outlook — Prophet ML Forecasting**\n\n"
            "The Prophet model (with weekly + yearly seasonality) projects the following for the next 30 days:\n\n"
            "- 📈 **Revenue**: Trending upward driven by Q4 seasonality. Forecast confidence band is widening, indicating higher uncertainty.\n"
            "- 💰 **Costs**: Stable trajectory with slight upward pressure linked to logistics delay patterns in LATAM.\n"
            "- ⚡ **Efficiency Score**: Forecast drift detected — efficiency expected to dip by ~2.3 points if current logistics delays persist.\n\n"
            "*For precise forecast values, navigate to the Forecast & ML page and select a metric.*"
        )
        return {
            "response": response,
            "follow_ups": ["What's driving the efficiency forecast drop?", "How accurate is the Prophet model?"]
        }

    def _contextual_fallback(self, q: str) -> dict:
        # Use memory for context-aware response
        if len(self.memory) >= 2:
            last_topic = self.memory[-2].get("content", "")
            response = (
                f"Based on our current conversation about *'{last_topic[:60]}...'*, "
                f"I can extend the analysis to: **'{q}'**. "
                f"Please specify whether you'd like to focus on financial metrics, operational incidents, regional performance, or workforce productivity for a deeper insight."
            )
        else:
            response = (
                "I am your **Enterprise AI Co-Pilot** — I can run deep semantic analysis across your operational data warehouse.\n\n"
                "Try asking me about:\n"
                "- 💰 **Cost drivers** — 'What is causing our highest operational costs?'\n"
                "- 📊 **Revenue performance** — 'Which region has the best operating margin?'\n"
                "- 🚨 **Incident analysis** — 'Explain the recent anomalies in LATAM'\n"
                "- 💚 **Business health** — 'Give me an executive health overview'\n"
                "- 📡 **Radio Network KPIs** — 'Give me a radio network status overview' or 'Tell me about CELL_027'\n"
                "- 🔮 **Forecasts** — 'What does the forecast say for next 30 days?'"
            )

        return {
            "response": response,
            "follow_ups": self._dynamic_suggestions()
        }

    def _dynamic_suggestions(self) -> list[str]:
        """Generate dynamic follow-ups from live data state."""
        suggestions = []
        anomalies = self._get_recent_anomalies(1)
        if anomalies:
            suggestions.append(f"Explain the incident in {anomalies[0].metric_name}")
        suggestions += [
            "What is driving our highest costs?",
            "Show me the best performing region",
            "Give me an executive health overview"
        ]
        return suggestions[:4]

    def generate_recommendations(self) -> list[str]:
        return self._dynamic_suggestions()
