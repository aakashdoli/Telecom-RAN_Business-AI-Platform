import { useEffect, useState } from 'react'
import { Download, Play, RadioTower, Upload } from 'lucide-react'
import { InfoPopover } from '../components/InfoPopover'
import { KpiCard } from '../components/KpiCard'
import { SectionHeader } from '../components/SectionHeader'
import { api, CAUSE_META, type ROPIngestOut } from '../lib/api'
import { getFaultInfo, getNextCheckInfo } from '../lib/glossary'

interface StreamPageProps {
  onDataUpdated?: () => void
}

export function StreamPage({ onDataUpdated }: StreamPageProps) {
  const [cells, setCells] = useState<string[]>([])
  const [cellId, setCellId] = useState('CELL_012')
  const [scenario, setScenario] = useState('interference')
  const [scope, setScope] = useState<'all' | 'single'>('all')
  const [webhookUrl, setWebhookUrl] = useState('')
  const [maxRows, setMaxRows] = useState(200)
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [lastResult, setLastResult] = useState<ROPIngestOut | null>(null)

  useEffect(() => {
    api.getRadioCells().then((res) => {
      setCells(res.cells)
      if (res.cells.length && !res.cells.includes(cellId)) {
        setCellId(res.cells[Math.min(11, res.cells.length - 1)])
      }
    })
  }, [])

  const handleEmit = async () => {
    setBusy('emit')
    setError(null)
    try {
      const res = await api.emitRop({
        cell_id: cellId,
        scenario,
        scope,
        webhook_url: webhookUrl.trim() || undefined,
      })
      setLastResult(res)
      onDataUpdated?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(null)
    }
  }

  const handlePublicLte = async () => {
    setBusy('lte')
    setError(null)
    try {
      const res = await api.streamPublicLte()
      setLastResult(res)
      onDataUpdated?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(null)
    }
  }

  const handleFileUpload = async (file: File) => {
    setBusy('csv')
    setError(null)
    try {
      const text = await file.text()
      const res = await api.uploadRadioCsv({
        filename: file.name,
        csv_text: text,
        max_rows: maxRows,
        webhook_url: webhookUrl.trim() || undefined,
      })
      setLastResult(res)
      onDataUpdated?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setBusy(null)
    }
  }

  const handleDownloadTemplate = async () => {
    const tpl = await api.getCsvTemplate()
    const blob = new Blob([tpl.csv], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = tpl.filename
    a.click()
    URL.revokeObjectURL(url)
  }

  const anomalies = (lastResult?.results || []).filter((r) => r.is_anomaly)

  return (
    <div className="space-y-5">
      {/* Control Grid */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {/* Emit Live ROP Batch */}
        <div className="noc-card p-5">
          <SectionHeader
            title="1. Emit Live 15-Min ROP Batch"
            info={{
              title: 'Live ROP Batch Emitter',
              items: [
                'Synthesizes a 15-minute Result Output Period (ROP) batch across 1 or all 50 cells and posts it to POST /ingest/rop.',
                'Scores rows in real time, persists KPIs and alerts to SQLite/PostgreSQL, and optionally dispatches an SSRF-guarded HTTPS webhook.',
              ],
            }}
          />

          <div className="space-y-3.5">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <label className="block">
                <span className="mb-1 block font-mono text-[10.5px] uppercase tracking-wider text-slate-400">
                  Target Cell
                </span>
                <select
                  value={cellId}
                  onChange={(e) => setCellId(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#070D1B] px-3 py-2 font-mono text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
                >
                  {cells.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>

              <label className="block">
                <span className="mb-1 flex items-center gap-1.5 font-mono text-[10.5px] uppercase tracking-wider text-slate-400">
                  <span>Fault Scenario</span>
                  <InfoPopover
                    {...(scenario === 'normal'
                      ? {
                          title: 'Nominal Operation',
                          items: ['Generates healthy diurnal KPI counters matching normal cell-hour baselines with no injected fault.'],
                        }
                      : getFaultInfo(scenario))}
                    size="xs"
                  />
                </span>
                <select
                  value={scenario}
                  onChange={(e) => setScenario(e.target.value)}
                  className="w-full rounded-lg border border-slate-700 bg-[#070D1B] px-3 py-2 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
                >
                  <option value="normal">Nominal (Healthy)</option>
                  <option value="interference">RF Interference (SINR drop + DCR)</option>
                  <option value="congestion">Traffic Congestion (PRB &gt; 96%)</option>
                  <option value="outage">Cell Outage (Sleeping Cell)</option>
                  <option value="handover_failure">Mobility Fault (HO drop)</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <span className="mb-1 block font-mono text-[10.5px] uppercase tracking-wider text-slate-400">
                  Batch Scope
                </span>
                <div className="grid grid-cols-2 gap-1.5 rounded-lg border border-slate-800 bg-[#070D1B] p-1">
                  {([
                    ['all', 'All 50 Cells'],
                    ['single', 'Single Cell'],
                  ] as const).map(([val, label]) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setScope(val)}
                      className={`rounded-md py-1.5 font-mono text-[11px] font-semibold transition-colors ${
                        scope === val ? 'bg-sky-600 text-white' : 'text-slate-400 hover:text-slate-200'
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <label className="block">
                <span className="mb-1 block font-mono text-[10.5px] uppercase tracking-wider text-slate-400">
                  Webhook URL (Optional)
                </span>
                <input
                  type="url"
                  value={webhookUrl}
                  onChange={(e) => setWebhookUrl(e.target.value)}
                  placeholder="https://alerts.example.com/hook"
                  className="w-full rounded-lg border border-slate-700 bg-[#070D1B] px-3 py-2 font-mono text-xs text-slate-100 placeholder:text-slate-600 focus:border-sky-500 focus:outline-none"
                />
              </label>
            </div>

            <button
              type="button"
              onClick={handleEmit}
              disabled={busy !== null}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-sky-600 px-4 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-sky-500 disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {busy === 'emit' ? 'Scoring & Persisting…' : 'Emit 15-Min ROP Batch'}
            </button>
          </div>
        </div>

        {/* Public 4G LTE & Custom CSV Connector */}
        <div className="noc-card p-5">
          <SectionHeader
            title="2. Public 4G LTE & CSV Connector"
            info={{
              title: 'Auto-Detecting CSV Connectors',
              items: [
                'Auto-detects 3 schemas with zero code changes: canonical 7-KPI CSV, public 33-cell 4G LTE OSS CSV, and 15-min lettered ROP KPI tables.',
                'Uploads are capped at 25 MB and 5,000 rows per request.',
              ],
            }}
            right={
              <button
                type="button"
                onClick={handleDownloadTemplate}
                className="inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 font-mono text-[11px] text-slate-300 hover:border-sky-500 hover:text-sky-300"
              >
                <Download className="h-3 w-3" />
                7-KPI CSV Template
              </button>
            }
          />

          <div className="space-y-3.5">
            <button
              type="button"
              onClick={handlePublicLte}
              disabled={busy !== null}
              className="inline-flex w-full items-center justify-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-4 py-2.5 text-xs font-semibold text-emerald-300 transition-colors hover:bg-emerald-500/25 disabled:opacity-50"
            >
              <RadioTower className="h-3.5 w-3.5" />
              {busy === 'lte' ? 'Streaming 33 Commercial LTE Cells…' : 'Stream 1 ROP · Public 33-Cell 4G LTE Data'}
            </button>

            <div className="flex items-center gap-3">
              <label className="flex flex-1 cursor-pointer items-center justify-center gap-2 rounded-lg border border-dashed border-slate-700 bg-[#070D1B] px-4 py-5 text-xs text-slate-300 transition-colors hover:border-sky-500/70 hover:text-white">
                <Upload className="h-4 w-4 text-sky-400" />
                <span>{busy === 'csv' ? 'Ingesting CSV…' : 'Upload Operator CSV (.csv)'}</span>
                <input
                  type="file"
                  accept=".csv,text/csv"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    if (f) handleFileUpload(f)
                    e.target.value = ''
                  }}
                />
              </label>
              <label className="w-28 shrink-0">
                <span className="mb-1 block font-mono text-[10px] uppercase tracking-wider text-slate-400">
                  Max Rows
                </span>
                <input
                  type="number"
                  min={1}
                  max={5000}
                  value={maxRows}
                  onChange={(e) => setMaxRows(Number(e.target.value) || 200)}
                  className="w-full rounded-lg border border-slate-700 bg-[#070D1B] px-2.5 py-2 font-mono text-xs text-slate-100"
                />
              </label>
            </div>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 font-mono text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Last Ingestion Telemetry */}
      {lastResult && (
        <div className="space-y-4">
          <SectionHeader
            title={`Ingestion Result · ${lastResult.rop_id}`}
            info={{
              title: 'Live Ingestion Output',
              items: [
                `Source: ${lastResult.source}${lastResult.detected_schema ? ` (schema: ${lastResult.detected_schema})` : ''}.`,
                `Persisted ${lastResult.persisted_kpis} KPI rows and ${lastResult.persisted_alerts} alerts to the SQL database.`,
              ],
            }}
          />

          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <KpiCard
              label="Rows Scored"
              value={String(lastResult.received_rows)}
              sub={lastResult.model_name}
              accent="#0EA5E9"
              info={{
                title: 'Rows Scored',
                items: ['Total 15-minute cell KPI rows processed in this POST /ingest/rop batch.'],
              }}
            />
            <KpiCard
              label="Anomalies Flagged"
              value={String(lastResult.anomalies_detected)}
              sub={`${lastResult.persisted_alerts} alerts stored`}
              accent={lastResult.anomalies_detected > 0 ? '#F43F5E' : '#10B981'}
              info={{
                title: 'Anomalies Flagged',
                items: ['Rows whose anomaly score exceeded the detector threshold and were persisted into radio_alerts.'],
              }}
            />
            <KpiCard
              label="End-to-End Latency"
              value={`${lastResult.latency_ms.toFixed(1)} ms`}
              sub="Score + DB + Explain"
              accent="#06B6D4"
              info={{
                title: 'End-to-End Ingestion Latency',
                items: ['Wall-clock time covering feature transform, detector inference, explanation generation, and SQLite/PostgreSQL persistence.'],
              }}
            />
            <KpiCard
              label="Webhook"
              value={lastResult.webhook_dispatched ? 'SENT' : 'IDLE'}
              sub="SSRF HTTPS Guard"
              accent="#F59E0B"
              info={{
                title: 'Outbound Alert Webhook',
                items: [
                  'Dispatches JSON alert payloads to Slack, Teams, or ServiceNow when an HTTPS webhook URL is supplied.',
                  'Protected by SSRF validation (blocks HTTP, localhost, private RFC1918 networks, and cloud metadata IPs).',
                ],
              }}
            />
          </div>

          {anomalies.length > 0 && (
            <div className="space-y-2">
              {anomalies.slice(0, 10).map((item, idx) => {
                const causeKey = item.likely_cause || 'unusual_activity'
                const meta = CAUSE_META[causeKey] || {
                  label: causeKey,
                  color: '#F43F5E',
                  badgeClass: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
                }
                return (
                  <div
                    key={`${item.cell_id}-${idx}`}
                    className="noc-card p-3.5"
                    style={{ borderLeftWidth: 3, borderLeftColor: meta.color }}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-slate-100">{item.cell_id}</span>
                        <span className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${meta.badgeClass}`}>
                          {meta.label}
                          <InfoPopover {...getFaultInfo(causeKey)} size="xs" />
                        </span>
                      </div>
                      <span className="font-mono text-[11px] text-slate-400">
                        Score {item.anomaly_score.toFixed(3)} / Thr {item.threshold.toFixed(3)}
                      </span>
                    </div>
                    {item.explanation && <p className="mt-1.5 text-xs text-slate-200">{item.explanation}</p>}
                    {item.next_check && (
                      <div className="mt-2 flex flex-wrap items-center gap-1.5 border-t border-slate-800/70 pt-1.5 text-[11.5px] text-slate-400">
                        <span className="font-mono text-[10px] font-bold uppercase text-sky-400">Next Check:</span>
                        <span>{item.next_check}</span>
                        <InfoPopover {...getNextCheckInfo(causeKey)} size="xs" />
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
