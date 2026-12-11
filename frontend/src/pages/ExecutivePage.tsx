import { useEffect, useState } from 'react'
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { KpiCard } from '../components/KpiCard'
import { SectionHeader } from '../components/SectionHeader'
import { api, type BusinessExecutiveResponse } from '../lib/api'
import { BUSINESS_KPI_GLOSSARY } from '../lib/glossary'

function fmtKpi(name: string, val: number): string {
  if (name.includes('Revenue')) return `$${(val / 1_000_000).toFixed(2)}M`
  if (name.includes('Margin') || name.includes('Efficiency')) return `${val.toFixed(1)}%`
  return val.toFixed(1)
}

function prodCellColor(v: number): string {
  if (v >= 84) return '#065F46'
  if (v >= 80) return '#0F766E'
  if (v >= 76) return '#0369A1'
  return '#9A3412'
}

export function ExecutivePage() {
  const [data, setData] = useState<BusinessExecutiveResponse | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api
      .getBusinessExecutive()
      .then(setData)
      .finally(() => setLoading(false))
  }, [])

  if (loading || !data) {
    return <div className="noc-card py-12 text-center font-mono text-xs text-slate-500">Loading executive BI…</div>
  }

  const accents = ['#0EA5E9', '#10B981', '#06B6D4', '#A855F7', '#F59E0B']

  return (
    <div className="space-y-5">
      {/* KPI Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {data.kpis.map((kpi, idx) => (
          <KpiCard
            key={kpi.name}
            label={kpi.name}
            value={fmtKpi(kpi.name, kpi.value)}
            sub={kpi.mom_growth != null ? `${kpi.mom_growth >= 0 ? '+' : ''}${kpi.mom_growth.toFixed(1)}% MoM` : 'Current Period'}
            accent={accents[idx % accents.length]}
            info={
              BUSINESS_KPI_GLOSSARY[kpi.name] || {
                title: kpi.name,
                items: ['Live corporate KPI computed by app/analytics/kpi_engine.py from operations_data.'],
              }
            }
          />
        ))}
      </div>

      {/* Revenue vs Costs & Regional Margins */}
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-5">
        <div className="noc-card p-4 xl:col-span-3">
          <SectionHeader
            title="Revenue vs Operational Costs (Monthly)"
            info={{
              title: 'Revenue & Cost Trajectory',
              items: [
                'Aggregates monthly revenue (area) against operational costs (bars) across all regions and departments.',
              ],
            }}
          />
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={data.monthly} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#16223D" strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="month" tick={{ fill: '#7C93B8', fontSize: 10 }} minTickGap={24} stroke="#1A2744" />
                <YAxis
                  tick={{ fill: '#7C93B8', fontSize: 10 }}
                  stroke="#1A2744"
                  width={54}
                  tickFormatter={(v) => `$${(Number(v) / 1000).toFixed(0)}k`}
                />
                <Tooltip
                  contentStyle={{ backgroundColor: '#081020', borderColor: '#1E2E4D', borderRadius: 8, fontSize: 12 }}
                />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Area
                  type="monotone"
                  dataKey="revenue"
                  name="Revenue"
                  stroke="#0EA5E9"
                  fill="#0EA5E9"
                  fillOpacity={0.14}
                  strokeWidth={2}
                  isAnimationActive={false}
                />
                <Bar
                  dataKey="costs"
                  name="Ops Costs"
                  fill="#F43F5E"
                  fillOpacity={0.7}
                  radius={[2, 2, 0, 0]}
                  isAnimationActive={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="noc-card p-4 xl:col-span-2">
          <SectionHeader
            title="Regional Operating Margin (%)"
            info={{
              title: 'Regional Operating Margin',
              items: [
                'Compares operating margin across APAC, EMEA, LATAM, and North America from operations_data.',
              ],
            }}
          />
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.regions} layout="vertical" margin={{ top: 8, right: 18, left: 10, bottom: 0 }}>
                <CartesianGrid stroke="#16223D" strokeDasharray="3 3" horizontal={false} />
                <XAxis type="number" tick={{ fill: '#7C93B8', fontSize: 10 }} stroke="#1A2744" unit="%" />
                <YAxis type="category" dataKey="region" tick={{ fill: '#CBD5E1', fontSize: 11 }} stroke="#1A2744" width={95} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#081020', borderColor: '#1E2E4D', borderRadius: 8, fontSize: 12 }}
                />
                <Bar
                  dataKey="margin"
                  name="Operating Margin %"
                  fill="#10B981"
                  radius={[0, 4, 4, 0]}
                  isAnimationActive={false}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Productivity Heatmap */}
      {data.heatmap && (
        <div className="noc-card overflow-x-auto p-4">
          <SectionHeader
            title="Department × Region Productivity Index"
            info={{
              title: 'Workforce Productivity Matrix',
              items: [
                'Mean employee productivity score (0–100) segmented by department and geographic region.',
              ],
            }}
          />
          <table className="noc-table w-full border-collapse text-left">
            <thead>
              <tr className="border-b border-[#1A2744]">
                <th className="px-4 py-2">Department</th>
                {data.heatmap.regions.map((r) => (
                  <th key={r} className="px-3 py-2 text-center">
                    {r}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[#131F38] font-mono">
              {data.heatmap.departments.map((dept, rIdx) => (
                <tr key={dept}>
                  <td className="px-4 py-2 font-sans text-xs font-semibold text-slate-200">{dept}</td>
                  {data.heatmap!.values[rIdx].map((val, cIdx) => (
                    <td key={cIdx} className="p-1.5 text-center">
                      <div
                        className="rounded py-1.5 text-xs font-semibold text-slate-100"
                        style={{ backgroundColor: prodCellColor(val) }}
                      >
                        {val.toFixed(1)}
                      </div>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
