import { useEffect, useState } from 'react'
import { Download } from 'lucide-react'
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { InfoPopover } from '../components/InfoPopover'
import { SectionHeader } from '../components/SectionHeader'
import { api, type BusinessForecastResponse } from '../lib/api'

const METRICS = ['Total Revenue', 'Total Costs', 'Efficiency Score']

export function ForecastPage() {
  const [metric, setMetric] = useState(METRICS[0])
  const [data, setData] = useState<BusinessForecastResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [exporting, setExporting] = useState(false)

  useEffect(() => {
    let active = true
    setLoading(true)
    api
      .getBusinessForecast(metric)
      .then((res) => {
        if (active) setData(res)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [metric])

  const handleExport = async () => {
    setExporting(true)
    try {
      const rep = await api.exportExecutiveReport()
      const blob = new Blob([rep.markdown], { type: 'text/markdown;charset=utf-8' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = rep.filename
      a.click()
      URL.revokeObjectURL(url)
    } finally {
      setExporting(false)
    }
  }

  return (
    <div className="space-y-5">
      <SectionHeader
        title={`30-Day Prophet Forecast · ${metric}`}
        info={{
          title: 'Multi-Metric Prophet Forecasting',
          items: [
            'Combines the trailing 90 days of operational history with a 30-day Prophet forecast and 95% confidence interval.',
            'Red points overlay Isolation Forest business incidents detected in the trailing window.',
          ],
        }}
        right={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={metric}
              onChange={(e) => setMetric(e.target.value)}
              className="rounded-lg border border-slate-700 bg-[#0A1224] px-3 py-1.5 text-xs text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              {METRICS.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
            <InfoPopover
              title={`Forecast Metric: ${metric}`}
              items={[
                'Prophet additive time-series model with weekly & yearly seasonality predicting the next 30 days.',
                'Shaded band shows the 95% forecast uncertainty interval.',
              ]}
              align="right"
            />

            <button
              type="button"
              onClick={handleExport}
              disabled={exporting}
              className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/15 px-3 py-1.5 font-mono text-[11px] font-semibold text-sky-300 hover:bg-sky-500/25 disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              {exporting ? 'Exporting…' : 'Executive Report (.md)'}
            </button>
          </div>
        }
      />

      <div className="noc-card p-4">
        <div className="h-80 w-full">
          {loading ? (
            <div className="flex h-full items-center justify-center font-mono text-xs text-slate-500">
              Loading forecast…
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={data?.series || []} margin={{ top: 8, right: 14, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#16223D" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="date" tick={{ fill: '#7C93B8', fontSize: 10 }} minTickGap={30} stroke="#1A2744" />
                <YAxis tick={{ fill: '#7C93B8', fontSize: 10 }} stroke="#1A2744" width={58} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#081020', borderColor: '#1E2E4D', borderRadius: 8, fontSize: 12 }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Area
                  type="monotone"
                  dataKey="upper"
                  name="Upper 95%"
                  stroke="none"
                  fill="#0EA5E9"
                  fillOpacity={0.14}
                  isAnimationActive={false}
                />
                <Line
                  type="monotone"
                  dataKey="historical"
                  name="Historical"
                  stroke="#64748B"
                  strokeWidth={1.7}
                  dot={false}
                  isAnimationActive={false}
                />
                <Line
                  type="monotone"
                  dataKey="predicted"
                  name={`Forecast (${data?.model_version || 'Prophet'})`}
                  stroke="#38BDF8"
                  strokeWidth={2.2}
                  strokeDasharray="5 3"
                  dot={false}
                  isAnimationActive={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      {/* Business Incident Logs */}
      <SectionHeader
        title={`Enterprise Operational Incident Log (${data?.incidents.length ?? 0})`}
        info={{
          title: 'Isolation Forest Business Incidents',
          items: [
            'Recent financial and operational anomalies flagged across enterprise_operations extracts.',
          ],
        }}
      />

      <div className="noc-card overflow-x-auto">
        <table className="noc-table w-full border-collapse text-left">
          <thead>
            <tr className="border-b border-[#1A2744]">
              <th className="px-4 py-2.5">Date</th>
              <th className="px-3 py-2.5">Metric</th>
              <th className="px-3 py-2.5">Severity</th>
              <th className="px-3 py-2.5 text-right">Confidence</th>
              <th className="px-4 py-2.5">Description</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#131F38]">
            {(data?.incidents || []).slice(0, 15).map((inc) => (
              <tr key={inc.id} className="hover:bg-slate-900/50">
                <td className="px-4 py-2 font-mono text-xs text-slate-400">{inc.date}</td>
                <td className="px-3 py-2 font-mono text-xs font-semibold text-slate-200">{inc.metric}</td>
                <td className="px-3 py-2">
                  <span
                    className={`rounded border px-2 py-0.5 font-mono text-[10px] font-bold ${
                      inc.severity === 'Critical'
                        ? 'border-rose-500/40 bg-rose-500/15 text-rose-300'
                        : 'border-amber-500/40 bg-amber-500/15 text-amber-300'
                    }`}
                  >
                    {inc.severity}
                  </span>
                </td>
                <td className="px-3 py-2 text-right font-mono text-xs text-slate-300">{inc.confidence}%</td>
                <td className="px-4 py-2 text-xs text-slate-300">{inc.description}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
