import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { InfoPopover } from '../components/InfoPopover'
import { KpiCard } from '../components/KpiCard'
import { SectionHeader } from '../components/SectionHeader'
import { api, CAUSE_META, type AlertsTriageResponse } from '../lib/api'
import { getFaultInfo, getKpiInfo, getNextCheckInfo } from '../lib/glossary'

export function TriagePage() {
  const [cells, setCells] = useState<string[]>([])
  const [cellFilter, setCellFilter] = useState('ALL')
  const [causeFilter, setCauseFilter] = useState('ALL')
  const [sortBy, setSortBy] = useState<'newest' | 'score'>('newest')
  const [limit, setLimit] = useState(20)
  const [data, setData] = useState<AlertsTriageResponse | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.getRadioCells().then((res) => setCells(res.cells))
  }, [])

  useEffect(() => {
    let active = true
    setLoading(true)
    api
      .getAlerts({ cell_id: cellFilter, cause: causeFilter, sort: sortBy, limit })
      .then((res) => {
        if (active) setData(res)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [cellFilter, causeFilter, sortBy, limit])

  const counts = data?.cause_counts || {}
  const chartData = (data?.distribution || []).map((d) => ({
    name: CAUSE_META[d.cause]?.label || d.cause,
    Critical: d.Critical,
    High: d.High,
  }))

  return (
    <div className="space-y-5">
      {/* 4 Fault Class KPI Cards */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { key: 'outage', label: 'Cell Outages', sub: 'Zero traffic / sleeping cell', color: '#F43F5E' },
          { key: 'congestion', label: 'Traffic Congestion', sub: 'PRB > 95% & DL drop', color: '#F59E0B' },
          { key: 'interference', label: 'RF Interference', sub: 'SINR crash & DCR spike', color: '#A855F7' },
          { key: 'handover_failure', label: 'Handover Failures', sub: 'Mobility / neighbor drops', color: '#06B6D4' },
        ].map((item) => (
          <KpiCard
            key={item.key}
            label={item.label}
            value={(counts[item.key] ?? 0).toLocaleString()}
            sub={item.sub}
            accent={item.color}
            info={getFaultInfo(item.key)}
          />
        ))}
      </div>

      {/* Distribution Chart */}
      <SectionHeader
        title="Fault Distribution by Root Cause & Severity"
        info={{
          title: 'Fault Severity Distribution',
          items: [
            'Critical severity marks the top 30% highest anomaly scores; High covers remaining confirmed alerts.',
            'Click filters below to narrow the operator triage queue by cell, fault class, or anomaly score.',
          ],
        }}
      />

      <div className="noc-card p-4">
        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="#16223D" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="name" tick={{ fill: '#9CB0CE', fontSize: 11 }} stroke="#1A2744" />
              <YAxis tick={{ fill: '#7C93B8', fontSize: 11 }} stroke="#1A2744" width={40} />
              <Tooltip
                contentStyle={{
                  backgroundColor: '#081020',
                  borderColor: '#1E2E4D',
                  borderRadius: 8,
                  fontSize: 12,
                }}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="Critical" fill="#F43F5E" radius={[4, 4, 0, 0]} isAnimationActive={false} />
              <Bar dataKey="High" fill="#F59E0B" radius={[4, 4, 0, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Operator Incident Triage Queue */}
      <SectionHeader
        title={`Operator Incident Triage Queue (${data ? `${data.alerts.length} / ${data.total_matching.toLocaleString()}` : '…'})`}
        info={{
          title: 'Grounded Alert Triage Cards',
          items: [
            'Each card surfaces the top-3 deviating KPIs (observed vs. cell-hour baseline z-score), plain-English root-cause diagnosis, and recommended field check.',
          ],
        }}
        right={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={cellFilter}
              onChange={(e) => setCellFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#0A1224] px-2.5 py-1.5 font-mono text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              <option value="ALL">All Cells</option>
              {cells.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            <select
              value={causeFilter}
              onChange={(e) => setCauseFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#0A1224] px-2.5 py-1.5 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              <option value="ALL">All Causes</option>
              {Object.entries(CAUSE_META)
                .slice(0, 4)
                .map(([key, meta]) => (
                  <option key={key} value={key}>
                    {meta.label}
                  </option>
                ))}
            </select>

            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as 'newest' | 'score')}
              className="rounded-lg border border-slate-700 bg-[#0A1224] px-2.5 py-1.5 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              <option value="newest">Newest First</option>
              <option value="score">Highest Score</option>
            </select>

            <select
              value={limit}
              onChange={(e) => setLimit(Number(e.target.value))}
              className="rounded-lg border border-slate-700 bg-[#0A1224] px-2 py-1.5 font-mono text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              {[10, 20, 35, 50].map((n) => (
                <option key={n} value={n}>
                  {n} rows
                </option>
              ))}
            </select>
          </div>
        }
      />

      {loading ? (
        <div className="noc-card py-10 text-center font-mono text-xs text-slate-500">Loading alerts…</div>
      ) : data && data.alerts.length === 0 ? (
        <div className="noc-card py-10 text-center font-mono text-xs text-emerald-400">
          All cells nominal for selected filters.
        </div>
      ) : (
        <div className="space-y-2.5">
          {data?.alerts.map((alert) => {
            const meta = CAUSE_META[alert.likely_cause] || {
              label: alert.likely_cause,
              color: '#F43F5E',
              badgeClass: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
            }
            const tsFmt = alert.timestamp.replace('T', ' ').slice(0, 16)
            return (
              <div
                key={alert.id}
                className="noc-card relative overflow-hidden p-4"
                style={{ borderLeftWidth: 3.5, borderLeftColor: meta.color }}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-bold text-slate-50">{alert.cell_id}</span>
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
                    <span className="font-mono text-[11px] text-slate-400">
                      Score <strong className="text-slate-200">{alert.anomaly_score.toFixed(2)}</strong>
                    </span>
                  </div>
                  <div className="flex items-center gap-2 font-mono text-[11px] text-slate-500">
                    <span>{tsFmt} UTC</span>
                    <span className="rounded border border-slate-800 bg-slate-900 px-1.5 py-0.5 text-[10px] text-slate-400">
                      {alert.explanation_source}
                    </span>
                  </div>
                </div>

                <p className="mt-2 text-[13px] leading-relaxed text-slate-200">{alert.explanation}</p>

                {alert.top_kpis.length > 0 && (
                  <div className="mt-2.5 flex flex-wrap gap-1.5">
                    {alert.top_kpis.map((k, idx) => (
                      <span
                        key={idx}
                        className="inline-flex items-center gap-1.5 rounded border border-slate-800 bg-[#060B16] px-2 py-0.5 font-mono text-[10.5px] text-slate-300"
                      >
                        <span>
                          {k.kpi}: <strong className="text-slate-100">{k.value}</strong>{' '}
                          <span className="text-slate-500">(z={k.z_score >= 0 ? `+${k.z_score}` : k.z_score})</span>
                        </span>
                        <InfoPopover {...getKpiInfo(k.kpi)} size="xs" />
                      </span>
                    ))}
                  </div>
                )}

                {alert.next_check && (
                  <div className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-slate-800/70 pt-2 text-xs text-slate-400">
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
      )}
    </div>
  )
}
