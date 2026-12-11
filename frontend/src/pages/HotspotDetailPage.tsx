import { useEffect, useState } from 'react'
import { ArrowLeft, Flame } from 'lucide-react'
import { InfoPopover } from '../components/InfoPopover'
import { KpiCard } from '../components/KpiCard'
import { SectionHeader } from '../components/SectionHeader'
import { api, CAUSE_META, type HotspotDetailResponse } from '../lib/api'
import { getFaultInfo, getKpiInfo, getNextCheckInfo } from '../lib/glossary'

interface HotspotDetailPageProps {
  cellId: string
  hour: number
  onOpenTelemetry: () => void
}

const HEAT_TIERS = [
  { key: 'blue', label: 'Low', range: '< 25%', color: '#0C2D57' },
  { key: 'sky', label: 'Moderate', range: '25–49%', color: '#0369A1' },
  { key: 'amber', label: 'Elevated', range: '50–74%', color: '#D97706' },
  { key: 'red', label: 'Red Hotspot', range: '≥ 75%', color: '#E11D48' },
] as const

export function HotspotDetailPage({ cellId, hour, onOpenTelemetry }: HotspotDetailPageProps) {
  const [data, setData] = useState<HotspotDetailResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const hh = String(hour).padStart(2, '0')

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)
    api
      .getHotspotDetail(cellId, hour)
      .then((res) => {
        if (active) setData(res)
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : String(e))
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [cellId, hour])

  if (loading) {
    return (
      <div className="noc-card py-14 text-center font-mono text-xs text-slate-400">
        Loading forensic breakdown for {cellId} @ {hh}:00 UTC…
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 font-mono text-xs text-rose-300">
        {error || 'Unable to load hotspot details.'}
      </div>
    )
  }

  const pctPeak = Math.round(data.density_ratio * 1000) / 10
  const domMeta = data.dominant_cause ? CAUSE_META[data.dominant_cause] : null

  return (
    <div className="space-y-5">
      {/* Top Action Bar & Color Trigger Banner */}
      <div
        className="noc-card relative overflow-hidden p-4"
        style={{ borderLeftWidth: 4, borderLeftColor: data.heat_color }}
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <span
              className="inline-flex h-10 w-10 items-center justify-center rounded-lg font-mono text-lg font-extrabold text-white shadow-lg"
              style={{ backgroundColor: data.heat_color }}
            >
              {data.alert_count}
            </span>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-base font-bold text-slate-50">
                  {data.cell_id} · {hh}:00–{hh}:59 UTC
                </span>
                <span
                  className="inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10.5px] font-bold uppercase text-white"
                  style={{
                    backgroundColor: `${data.heat_color}33`,
                    borderColor: `${data.heat_color}99`,
                  }}
                >
                  <Flame className="h-3 w-3" />
                  {data.heat_label}
                </span>
              </div>
              <div className="mt-1 font-mono text-xs text-slate-400">
                Density: <strong className="text-slate-100">{data.alert_count}</strong> /{' '}
                <strong className="text-slate-200">{data.max_network_count}</strong> network peak (
                <strong style={{ color: data.heat_color === '#081021' ? '#94A3B8' : data.heat_color }}>
                  {pctPeak.toFixed(1)}%
                </strong>
                )
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={onOpenTelemetry}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900/90 px-3 py-1.5 font-mono text-xs font-semibold text-slate-200 transition-colors hover:border-sky-500 hover:text-sky-300"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Cell Telemetry
          </button>
        </div>

        {/* Visual Color Threshold Scale */}
        <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {HEAT_TIERS.map((t) => {
            const active = data.heat_tier === t.key
            return (
              <div
                key={t.key}
                className={`rounded-lg border px-3 py-2 transition-all ${
                  active
                    ? 'border-white/70 bg-slate-900/90 ring-1 ring-white/30'
                    : 'border-slate-800/80 bg-[#070D1B] opacity-55'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 font-mono text-[10.5px] font-bold uppercase text-slate-200">
                    <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: t.color }} />
                    {t.label}
                  </span>
                  <span className="font-mono text-[10px] text-slate-400">{t.range}</span>
                </div>
                {active && (
                  <div className="mt-1 font-mono text-[10px] font-semibold text-sky-300">
                    ACTIVE TIER ({pctPeak.toFixed(1)}%)
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>

      {/* 4 Forensic KPI Cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label="Alerts in Slot"
          value={String(data.alert_count)}
          sub={`${data.critical_count} Critical · ${data.high_count} High`}
          accent={data.heat_color}
          info={{
            title: 'Alerts in Cell × Hour Slot',
            items: [
              `Number of flagged 15-minute ROP intervals for ${data.cell_id} occurring during UTC hour ${hh}:00–${hh}:59 across the test window.`,
              'Critical = top 30% highest anomaly scores; High = remaining confirmed anomalies.',
            ],
          }}
        />
        <KpiCard
          label="Dominant Root Cause"
          value={domMeta?.label || data.dominant_cause || 'None'}
          sub={
            Object.entries(data.cause_breakdown)
              .map(([k, v]) => `${CAUSE_META[k]?.label || k}: ${v}`)
              .join(' · ') || 'No faults'
          }
          accent={domMeta?.color || '#0EA5E9'}
          info={getFaultInfo(data.dominant_cause || 'unusual_activity')}
        />
        <KpiCard
          label="Peak Anomaly Score"
          value={data.peak_score.toFixed(2)}
          sub={`Slot Avg ${data.avg_score.toFixed(2)}`}
          accent="#F59E0B"
          info={{
            title: 'Anomaly Score',
            items: [
              'Continuous outlier score returned by the production detector (higher = stronger multi-KPI deviation from normal cell-hour behavior).',
            ],
          }}
        />
        <KpiCard
          label="Network Peak Share"
          value={`${pctPeak.toFixed(1)}%`}
          sub={`${data.alert_count} vs max ${data.max_network_count} alerts/hr`}
          accent="#06B6D4"
          info={{
            title: 'Why This Cell Is Colored Red / Amber / Blue',
            items: [
              'Heatmap cell color is determined by ratio = (alerts in this cell & UTC hour) / (network-wide max alerts in any single cell-hour).',
              'Red Hotspot: ≥ 75% of network peak · Elevated Amber: 50–74% · Moderate Sky: 25–49% · Low Blue: < 25%.',
            ],
          }}
        />
      </div>

      {/* 7-KPI Observed vs Baseline Table */}
      <SectionHeader
        title={`RF Counter Deviation · ${data.cell_id} @ ${hh}:00 UTC vs Normal Baseline`}
        info={{
          title: 'Observed vs Normal Cell-Hour Baseline',
          items: [
            `Compares the mean KPI values during the ${data.alert_count} flagged ROP intervals at ${hh}:00 UTC against normal healthy intervals for ${data.cell_id} at the same hour.`,
            'Highlights exact physical RF degradations (e.g., SINR collapse, PRB saturation, throughput drop, drop-call spike).',
          ],
        }}
      />

      <div className="noc-card overflow-x-auto">
        <table className="noc-table w-full border-collapse text-left">
          <thead>
            <tr className="border-b border-[#1A2744]">
              <th className="px-4 py-2.5">Radio KPI Counter</th>
              <th className="px-3 py-2.5 text-right">Flagged Slot Avg</th>
              <th className="px-3 py-2.5 text-right">Normal {hh}:00 Baseline</th>
              <th className="px-3 py-2.5 text-right">Delta</th>
              <th className="px-4 py-2.5 text-right">Deviation (%)</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#131F38] font-mono">
            {data.kpi_comparison.map((row) => {
              const absPct = row.pct_diff != null ? Math.abs(row.pct_diff) : 0
              const severe = absPct >= 25
              return (
                <tr key={row.kpi} className="hover:bg-slate-900/50">
                  <td className="px-4 py-2.5 font-sans text-xs font-semibold text-slate-200">
                    <span className="inline-flex items-center gap-1.5">
                      <span>
                        {row.label} <span className="font-mono text-[10.5px] text-slate-500">({row.unit})</span>
                      </span>
                      <InfoPopover {...getKpiInfo(row.kpi)} size="xs" />
                    </span>
                  </td>
                  <td className="px-3 py-2.5 text-right font-semibold text-slate-100">
                    {row.observed_avg != null ? row.observed_avg.toFixed(2) : '—'}
                  </td>
                  <td className="px-3 py-2.5 text-right text-slate-400">
                    {row.baseline_avg != null ? row.baseline_avg.toFixed(2) : '—'}
                  </td>
                  <td
                    className={`px-3 py-2.5 text-right font-semibold ${
                      severe ? 'text-rose-400' : 'text-slate-300'
                    }`}
                  >
                    {row.delta != null ? `${row.delta >= 0 ? '+' : ''}${row.delta.toFixed(2)}` : '—'}
                  </td>
                  <td
                    className={`px-4 py-2.5 text-right font-semibold ${
                      severe ? 'text-rose-400' : absPct >= 10 ? 'text-amber-300' : 'text-slate-400'
                    }`}
                  >
                    {row.pct_diff != null ? `${row.pct_diff >= 0 ? '+' : ''}${row.pct_diff.toFixed(1)}%` : '—'}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      {/* Individual Flagged 15-Min ROP Incidents */}
      <SectionHeader
        title={`All Flagged 15-Min ROP Incidents (${data.alerts.length})`}
        info={{
          title: 'Individual ROP Incident Forensics',
          items: [
            'Lists every flagged 15-minute interval contributing to this heatmap cell, ordered by highest anomaly score.',
            'Includes complete 7-KPI raw counter snapshot, top-3 z-score drivers, plain-English diagnosis, and field action.',
          ],
        }}
      />

      <div className="space-y-3">
        {data.alerts.map((alert) => {
          const meta = CAUSE_META[alert.likely_cause] || {
            label: alert.likely_cause,
            color: '#F43F5E',
            badgeClass: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
          }
          const tsFmt = alert.timestamp.replace('T', ' ').slice(0, 16)
          return (
            <div
              key={alert.id}
              className="noc-card overflow-hidden p-4"
              style={{ borderLeftWidth: 4, borderLeftColor: meta.color }}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-sm font-bold text-slate-50">{tsFmt} UTC</span>
                  <span
                    className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${meta.badgeClass}`}
                  >
                    {meta.label}
                    <InfoPopover {...getFaultInfo(alert.likely_cause)} size="xs" />
                  </span>
                  <span
                    className={`rounded border px-2 py-0.5 font-mono text-[10px] font-semibold ${
                      alert.severity === 'Critical'
                        ? 'border-rose-500/40 bg-rose-500/15 text-rose-300'
                        : 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                    }`}
                  >
                    {alert.severity}
                  </span>
                  <span className="font-mono text-xs text-slate-400">
                    Score <strong className="text-slate-100">{alert.anomaly_score.toFixed(3)}</strong>
                  </span>
                </div>
                <div className="flex items-center gap-2 font-mono text-[10.5px] text-slate-500">
                  <span>{alert.model_name}</span>
                  <span className="rounded border border-slate-800 bg-slate-900 px-1.5 py-0.5 text-slate-400">
                    {alert.explanation_source}
                  </span>
                </div>
              </div>

              <p className="mt-2.5 text-[13px] leading-relaxed text-slate-100">{alert.explanation}</p>

              {/* Top-3 Z-Score Contributors */}
              {alert.top_kpis.length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-1.5">
                  {alert.top_kpis.map((k, idx) => (
                    <span
                      key={idx}
                      className="inline-flex items-center gap-1.5 rounded border border-sky-500/30 bg-sky-500/10 px-2 py-0.5 font-mono text-[10.5px] text-sky-200"
                    >
                      <span>
                        {k.kpi}: <strong>{k.value}</strong> vs {k.baseline} (z=
                        {k.z_score >= 0 ? `+${k.z_score}` : k.z_score})
                      </span>
                      <InfoPopover {...getKpiInfo(k.kpi)} size="xs" />
                    </span>
                  ))}
                </div>
              )}

              {/* Full 7-KPI Raw Counter Snapshot */}
              {alert.raw_kpis && (
                <div className="mt-3 grid grid-cols-2 gap-2 rounded-lg border border-slate-800/80 bg-[#060B16] p-2.5 sm:grid-cols-4 lg:grid-cols-7">
                  {(
                    [
                      ['avg_sinr_db', 'SINR', `${alert.raw_kpis.avg_sinr_db} dB`],
                      ['prb_utilization_pct', 'PRB Util', `${alert.raw_kpis.prb_utilization_pct}%`],
                      ['throughput_mbps', 'DL Thr', `${alert.raw_kpis.throughput_mbps} Mbps`],
                      ['drop_call_rate_pct', 'Drop Rate', `${alert.raw_kpis.drop_call_rate_pct}%`],
                      ['handover_success_pct', 'HO Succ', `${alert.raw_kpis.handover_success_pct}%`],
                      ['traffic_gb', 'Traffic', `${alert.raw_kpis.traffic_gb} GB`],
                      ['active_users', 'Active UEs', `${alert.raw_kpis.active_users}`],
                    ] as const
                  ).map(([kpiKey, lbl, val]) => (
                    <div key={kpiKey}>
                      <div className="flex items-center gap-1 font-mono text-[9.5px] uppercase tracking-wider text-slate-500">
                        <span>{lbl}</span>
                        <InfoPopover {...getKpiInfo(kpiKey)} size="xs" />
                      </div>
                      <div className="mt-0.5 font-mono text-xs font-semibold text-slate-200">{val}</div>
                    </div>
                  ))}
                </div>
              )}

              {alert.next_check && (
                <div className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-slate-800/70 pt-2 text-xs text-slate-300">
                  <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-sky-400">
                    Next Check:
                  </span>
                  <span>{alert.next_check}</span>
                  <InfoPopover {...getNextCheckInfo(alert.likely_cause)} size="xs" />
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
