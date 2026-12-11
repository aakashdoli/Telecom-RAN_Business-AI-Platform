import { useEffect, useMemo, useState } from 'react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { InfoPopover } from '../components/InfoPopover'
import { KpiCard } from '../components/KpiCard'
import { SectionHeader } from '../components/SectionHeader'
import { getFaultInfo, getKpiInfo } from '../lib/glossary'
import {
  api,
  CAUSE_META,
  KPI_OPTIONS,
  type CellTelemetryResponse,
  type HeatmapResponse,
  type OverviewData,
  type TelemetryPoint,
} from '../lib/api'

interface TelemetryPageProps {
  overview: OverviewData | null
}

const CORRELATED_KPIS: Array<{ key: keyof TelemetryPoint; label: string; color: string; unit: string }> = [
  { key: 'prb_utilization_pct', label: 'PRB Utilization (%)', color: '#06B6D4', unit: '%' },
  { key: 'throughput_mbps', label: 'DL Throughput (Mbps)', color: '#10B981', unit: 'Mbps' },
  { key: 'drop_call_rate_pct', label: 'Drop Call Rate (%)', color: '#F59E0B', unit: '%' },
  { key: 'handover_success_pct', label: 'Handover Success (%)', color: '#38BDF8', unit: '%' },
]

function heatColor(val: number, maxVal: number): string {
  if (val <= 0 || maxVal <= 0) return '#081021'
  const r = val / maxVal
  if (r < 0.25) return '#0C2D57'
  if (r < 0.5) return '#0369A1'
  if (r < 0.75) return '#D97706'
  return '#E11D48'
}

export function TelemetryPage({ overview }: TelemetryPageProps) {
  const [cells, setCells] = useState<string[]>([])
  const [selectedCell, setSelectedCell] = useState<string>('')
  const [selectedKpi, setSelectedKpi] = useState<keyof TelemetryPoint>('avg_sinr_db')
  const [windowMode, setWindowMode] = useState<'4d' | '14d'>('4d')
  const [telemetry, setTelemetry] = useState<CellTelemetryResponse | null>(null)
  const [heatmap, setHeatmap] = useState<HeatmapResponse | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true
    Promise.all([api.getRadioCells(), api.getHeatmap()]).then(([cRes, hRes]) => {
      if (!active) return
      setCells(cRes.cells)
      setSelectedCell(cRes.default_cell || cRes.cells[0] || '')
      setHeatmap(hRes)
    })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (!selectedCell) return
    let active = true
    setLoading(true)
    api
      .getCellTelemetry(selectedCell, windowMode)
      .then((res) => {
        if (active) setTelemetry(res)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [selectedCell, windowMode])

  const kpiMeta = useMemo(
    () => KPI_OPTIONS.find((k) => k.key === selectedKpi) || KPI_OPTIONS[0],
    [selectedKpi]
  )

  const radio = overview?.radio
  const series = telemetry?.series || []
  const explainerMode = radio?.explainer_mode || 'template'

  return (
    <div className="space-y-5">
      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Monitored Radio Cells"
          value={radio ? String(radio.cells) : '—'}
          sub={radio ? `${radio.total_rops.toLocaleString()} ROP intervals (15-min)` : '—'}
          accent="#0EA5E9"
          info={{
            title: 'Monitored Radio Cells & ROPs',
            items: [
              'Total 4G/5G sectors tracked in cell_kpis.',
              'ROP (Result Output Period) = standard 15-minute telecom OSS performance counter aggregation interval (96 intervals/day per cell).',
            ],
          }}
        />
        <KpiCard
          label="Active Alerts Logged"
          value={radio ? radio.alerts.toLocaleString() : '—'}
          sub={radio ? `${radio.critical_alerts} Critical · ${radio.high_alerts} High` : '—'}
          accent="#F43F5E"
          info={{
            title: 'Active RAN Alerts',
            items: [
              'Total anomalous 15-minute cell intervals stored in radio_alerts.',
              'Critical = top 30% highest anomaly scores; High = remaining confirmed anomalies above detector threshold.',
            ],
          }}
        />
        <KpiCard
          label={`Top Detector (${radio?.best_model || 'lof_novelty'})`}
          value={radio?.best_f1 != null ? `F1 ${radio.best_f1.toFixed(3)}` : '—'}
          sub={
            radio?.best_pr_auc != null
              ? `PR-AUC ${radio.best_pr_auc.toFixed(3)} · Recall ${((radio.best_recall || 0) * 100).toFixed(1)}%`
              : '—'
          }
          accent="#10B981"
          info={{
            title: 'Selected Production Detector',
            items: [
              'Automatically selected by highest test F1 score (with PR-AUC tie-breaker) on the unseen 4-day chronological split.',
              'All scalers and decision thresholds are fitted strictly on Days 1–10 with zero test leakage.',
            ],
          }}
        />
        <KpiCard
          label="Alert Explainer Mode"
          value={explainerMode === 'template' ? 'Template' : explainerMode.toUpperCase()}
          sub={explainerMode === 'template' ? 'Offline KPI rules · LLM optional' : 'Live LLM grounded'}
          accent="#06B6D4"
          info={{
            title: 'Alert Explainer Mode',
            items: [
              'Runs 100% offline using deterministic KPI-grounded threshold rules by default.',
              'Set GEMINI_API_KEY or AWS Bedrock credentials and run with --use-llm to enable live LLM explanations.',
              'Cause-match percentage is intentionally not reported in offline template mode to avoid circular metrics.',
            ],
          }}
        />
      </div>

      {/* Primary KPI Trace */}
      <SectionHeader
        title="Sector KPI Time-Series Inspector"
        info={{
          title: 'Sector KPI Time-Series Inspector',
          items: [
            'Displays 15-minute cell KPI traces with color-coded anomaly markers aligned to detected faults.',
            'Hover any timestamp to inspect the observed KPI value, anomaly score, and grounded diagnosis.',
            'Switch between the unseen 4-day chronological test split and the full 14-day history.',
          ],
        }}
        right={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={selectedCell}
              onChange={(e) => setSelectedCell(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#0A1224] px-2.5 py-1.5 font-mono text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              {cells.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            <select
              value={String(selectedKpi)}
              onChange={(e) => setSelectedKpi(e.target.value as keyof TelemetryPoint)}
              className="rounded-lg border border-slate-700 bg-[#0A1224] px-2.5 py-1.5 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              {KPI_OPTIONS.map((k) => (
                <option key={String(k.key)} value={String(k.key)}>
                  {k.label} ({k.unit})
                </option>
              ))}
            </select>

            <div className="inline-flex rounded-lg border border-slate-700 bg-[#0A1224] p-0.5">
              {(['4d', '14d'] as const).map((w) => (
                <button
                  key={w}
                  type="button"
                  onClick={() => setWindowMode(w)}
                  className={`rounded-md px-2.5 py-1 font-mono text-[11px] font-semibold transition-colors ${
                    windowMode === w
                      ? 'bg-sky-600 text-white'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {w === '4d' ? '4D Test' : '14D Full'}
                </button>
              ))}
            </div>
          </div>
        }
      />

      <div className="noc-card p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs font-bold text-slate-100">{selectedCell || '—'}</span>
            <span className="text-slate-600">·</span>
            <span className="text-xs font-medium text-slate-300">
              {kpiMeta.label} ({kpiMeta.unit})
            </span>
            <InfoPopover {...getKpiInfo(String(selectedKpi))} size="xs" />
          </div>
          <div className="flex flex-wrap items-center gap-3 font-mono text-[10.5px] text-slate-400">
            {Object.entries(CAUSE_META)
              .slice(0, 4)
              .map(([key, meta]) => (
                <span key={key} className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full" style={{ backgroundColor: meta.color }} />
                  <span>{meta.label}</span>
                  <InfoPopover {...getFaultInfo(key)} size="xs" align="right" />
                </span>
              ))}
          </div>
        </div>

        <div className="h-80 w-full">
          {loading ? (
            <div className="flex h-full items-center justify-center font-mono text-xs text-slate-500">
              Loading telemetry…
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={series} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="kpiGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#0EA5E9" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#0EA5E9" stopOpacity={0.01} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#16223D" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="label"
                  tick={{ fill: '#7C93B8', fontSize: 10 }}
                  minTickGap={42}
                  stroke="#1A2744"
                />
                <YAxis tick={{ fill: '#7C93B8', fontSize: 10 }} stroke="#1A2744" width={48} />
                <Tooltip
                  content={({ active, payload }) => {
                    if (!active || !payload?.length) return null
                    const pt = payload[0].payload as TelemetryPoint
                    const val = pt[selectedKpi]
                    const causeMeta = pt.alert_cause ? CAUSE_META[pt.alert_cause] : null
                    return (
                      <div className="max-w-xs rounded-lg border border-sky-500/30 bg-[#081020]/95 p-3 shadow-xl">
                        <div className="font-mono text-[11px] font-semibold text-slate-200">
                          {pt.label} UTC
                        </div>
                        <div className="mt-1 font-mono text-sm font-bold text-sky-400">
                          {String(val)} {kpiMeta.unit}
                        </div>
                        {pt.alert_cause && (
                          <div className="mt-2 border-t border-slate-800 pt-2">
                            <div className="flex items-center justify-between gap-2">
                              <span
                                className="font-mono text-[10px] font-bold uppercase"
                                style={{ color: causeMeta?.color || '#F43F5E' }}
                              >
                                {causeMeta?.label || pt.alert_cause}
                              </span>
                              <span className="font-mono text-[10px] text-slate-400">
                                Score {pt.alert_score?.toFixed(2)}
                              </span>
                            </div>
                            {pt.alert_explanation && (
                              <p className="mt-1 text-[11px] leading-snug text-slate-300">
                                {pt.alert_explanation}
                              </p>
                            )}
                          </div>
                        )}
                      </div>
                    )
                  }}
                />
                <Area
                  type="monotone"
                  dataKey={String(selectedKpi)}
                  stroke="#0EA5E9"
                  strokeWidth={2}
                  fill="url(#kpiGrad)"
                  isAnimationActive={false}
                  dot={(props) => {
                    const { cx, cy, payload } = props as { cx?: number; cy?: number; payload?: TelemetryPoint }
                    if (!payload?.alert_cause || cx == null || cy == null) return <g key={`empty-${cx}-${cy}`} />
                    const col = CAUSE_META[payload.alert_cause]?.color || '#F43F5E'
                    return (
                      <circle
                        key={`dot-${payload.timestamp}`}
                        cx={cx}
                        cy={cy}
                        r={4.5}
                        fill={col}
                        stroke="#F8FAFC"
                        strokeWidth={1.2}
                      />
                    )
                  }}
                  activeDot={{ r: 5, fill: '#38BDF8', stroke: '#FFFFFF', strokeWidth: 1.5 }}
                />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      {/* 4 Correlated Sector KPI Traces */}
      <SectionHeader
        title="Correlated Sector KPI Signatures"
        info={{
          title: 'Correlated Sector KPI Signatures',
          items: [
            'Shows synchronized PRB load, DL throughput, drop call rate, and handover success for the active cell.',
            'Red markers pinpoint anomaly timestamps so RF engineers can confirm multi-KPI fault signatures.',
          ],
        }}
      />

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        {CORRELATED_KPIS.map((spec) => (
          <div key={String(spec.key)} className="noc-card p-3.5">
            <div className="mb-2 flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <span className="font-mono text-[11px] font-semibold text-slate-300">{spec.label}</span>
                <InfoPopover {...getKpiInfo(String(spec.key))} size="xs" />
              </div>
              <span className="font-mono text-[11px] text-slate-500">
                {series.length ? `${String(series[series.length - 1][spec.key])} ${spec.unit}` : '—'}
              </span>
            </div>
            <div className="h-44 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={series} margin={{ top: 4, right: 6, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#152039" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="label" tick={{ fill: '#647A9C', fontSize: 9 }} minTickGap={50} stroke="#18243E" />
                  <YAxis tick={{ fill: '#647A9C', fontSize: 9 }} stroke="#18243E" width={38} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#081020',
                      borderColor: '#1E2E4D',
                      borderRadius: 8,
                      fontSize: 11,
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey={String(spec.key)}
                    stroke={spec.color}
                    strokeWidth={1.6}
                    fill={spec.color}
                    fillOpacity={0.08}
                    isAnimationActive={false}
                    dot={(props) => {
                      const { cx, cy, payload } = props as { cx?: number; cy?: number; payload?: TelemetryPoint }
                      if (!payload?.alert_cause || cx == null || cy == null) return <g key={`m-${cx}-${cy}`} />
                      return <circle key={`a-${payload.timestamp}`} cx={cx} cy={cy} r={3} fill="#F43F5E" />
                    }}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        ))}
      </div>

      {/* Cell x Hour Alert Density Matrix */}
      <SectionHeader
        title="Network Alert Density Matrix (Cell × Hour UTC)"
        info={{
          title: 'Alert Density Heatmap',
          items: [
            'Aggregates alert frequency across the top 18 active cells by UTC hour of day (00h–23h).',
            'Color tiers relative to peak cell-hour: Red ≥ 75% · Amber 50–74% · Sky 25–49% · Blue < 25%.',
            'Click any numbered tile to open a dedicated new tab with complete forensic root-cause details.',
          ],
        }}
      />

      <div className="noc-card overflow-x-auto p-4">
        {heatmap && heatmap.cells.length > 0 ? (
          <div className="min-w-[680px]">
            <div className="mb-1.5 grid grid-cols-[88px_repeat(24,minmax(0,1fr))] gap-1">
              <div className="font-mono text-[10px] text-slate-500">CELL</div>
              {heatmap.hours.map((h) => (
                <div key={h} className="text-center font-mono text-[9.5px] text-slate-500">
                  {String(h).padStart(2, '0')}
                </div>
              ))}
            </div>
            <div className="space-y-1">
              {heatmap.cells.map((cid, rIdx) => (
                <div key={cid} className="grid grid-cols-[88px_repeat(24,minmax(0,1fr))] items-center gap-1">
                  <button
                    type="button"
                    onClick={() => setSelectedCell(cid)}
                    className={`truncate text-left font-mono text-[10.5px] transition-colors ${
                      selectedCell === cid ? 'font-bold text-sky-400' : 'text-slate-400 hover:text-sky-300'
                    }`}
                  >
                    {cid}
                  </button>
                  {heatmap.matrix[rIdx].map((cnt, cIdx) =>
                    cnt > 0 ? (
                      <a
                        key={cIdx}
                        href={`/?view=hotspot&cell=${encodeURIComponent(cid)}&hour=${cIdx}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        title={`${cid} · ${String(cIdx).padStart(2, '0')}:00 UTC → ${cnt} alerts (click to inspect in new tab)`}
                        className="flex h-5 items-center justify-center rounded-[3px] font-mono text-[9.5px] font-semibold text-white transition-transform hover:z-10 hover:scale-110 hover:ring-1 hover:ring-white/90"
                        style={{ backgroundColor: heatColor(cnt, heatmap.max_count) }}
                      >
                        {cnt}
                      </a>
                    ) : (
                      <div
                        key={cIdx}
                        title={`${cid} · ${String(cIdx).padStart(2, '0')}:00 UTC → 0 alerts`}
                        className="flex h-5 items-center justify-center rounded-[3px] font-mono text-[9px] text-slate-600"
                        style={{ backgroundColor: heatColor(0, heatmap.max_count) }}
                      />
                    )
                  )}
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="py-6 text-center font-mono text-xs text-slate-500">No alert density data.</div>
        )}
      </div>
    </div>
  )
}
