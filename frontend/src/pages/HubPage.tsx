import { Activity, ArrowUpRight, BarChart3, Bot, Cpu, Radio, ShieldAlert, TrendingUp } from 'lucide-react'
import { InfoPopover } from '../components/InfoPopover'
import { KpiCard } from '../components/KpiCard'
import type { OverviewData } from '../lib/api'

export type NavTab =
  | 'hub'
  | 'telemetry'
  | 'triage'
  | 'stream'
  | 'benchmarks'
  | 'copilot'
  | 'executive'
  | 'forecast'

interface HubPageProps {
  overview: OverviewData | null
  onNavigate: (tab: NavTab) => void
}

function fmtCurrency(val: number | null | undefined): string {
  if (val == null) return '—'
  if (val >= 1_000_000) return `$${(val / 1_000_000).toFixed(2)}M`
  if (val >= 1_000) return `$${(val / 1_000).toFixed(0)}k`
  return `$${val.toFixed(0)}`
}

export function HubPage({ overview, onNavigate }: HubPageProps) {
  const radio = overview?.radio
  const biz = overview?.business

  const workspaces: Array<{
    id: NavTab
    code: string
    title: string
    accent: string
    icon: typeof Radio
    metrics: Array<{ k: string; v: string }>
    info: string[]
    quickLinks?: Array<{ label: string; tab: NavTab }>
  }> = [
    {
      id: 'telemetry',
      code: '01 · RAN OPERATIONS',
      title: 'Radio Network Suite',
      accent: '#0EA5E9',
      icon: Radio,
      metrics: [
        { k: 'Cells', v: radio ? String(radio.cells) : '—' },
        { k: 'Alerts', v: radio ? radio.alerts.toLocaleString() : '—' },
        { k: 'Top Model', v: radio ? `${radio.best_model} (${radio.best_f1?.toFixed(3) ?? '—'})` : '—' },
      ],
      info: [
        '4G/5G cell KPI telemetry monitoring across 15-minute Result Output Period (ROP) intervals.',
        'Includes Cell Telemetry, Alert Triage Queue, Live ROP Stream, and ML & CPU Hardware Benchmarks.',
      ],
      quickLinks: [
        { label: 'Telemetry', tab: 'telemetry' },
        { label: 'Triage', tab: 'triage' },
        { label: 'ROP Stream', tab: 'stream' },
        { label: 'ML & HW', tab: 'benchmarks' },
      ],
    },
    {
      id: 'copilot',
      code: '02 · CONVERSATIONAL SQL',
      title: 'Unified AI Co-Pilot',
      accent: '#06B6D4',
      icon: Bot,
      metrics: [
        { k: 'Sources', v: 'RAN + BI SQL' },
        { k: 'Mode', v: radio?.explainer_mode === 'template' ? 'Offline Grounded' : (radio?.explainer_mode ?? '—') },
        { k: 'Tables', v: '6 Live Tables' },
      ],
      info: [
        'Ask plain-English questions directly against live CellKPI, RadioAlert, OperationalData, and KPIResult tables.',
        'All numbers are queried live from SQLite/PostgreSQL with zero fabrication.',
      ],
    },
    {
      id: 'executive',
      code: '03 · CORPORATE BI',
      title: 'Executive Analytics',
      accent: '#10B981',
      icon: BarChart3,
      metrics: [
        { k: 'Revenue', v: fmtCurrency(biz?.total_revenue) },
        { k: 'Gross Margin', v: biz?.gross_margin != null ? `${biz.gross_margin.toFixed(1)}%` : '—' },
        { k: 'Regions', v: biz ? String(biz.regions) : '—' },
      ],
      info: [
        'Corporate revenue vs. operational cost trends, regional operating margins, and department productivity heatmaps.',
        'Synced from enterprise_operations extracts in the SQL warehouse.',
      ],
    },
    {
      id: 'forecast',
      code: '04 · PREDICTIVE ML',
      title: 'Forecast & Control',
      accent: '#F59E0B',
      icon: TrendingUp,
      metrics: [
        { k: 'Ops Records', v: biz ? biz.ops_rows.toLocaleString() : '—' },
        { k: 'Forecast Pts', v: biz ? biz.forecasts.toLocaleString() : '—' },
        { k: 'BI Incidents', v: biz ? biz.anomalies.toLocaleString() : '—' },
      ],
      info: [
        '30-day Prophet multi-metric forecasts with 95% confidence bands and Isolation Forest business incident logs.',
        'Includes one-click Markdown Executive Summary export.',
      ],
    },
  ]

  return (
    <div className="space-y-6">
      {/* Live Global KPI Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Monitored Radio Cells"
          value={radio ? String(radio.cells) : '—'}
          sub={radio ? `${radio.total_rops.toLocaleString()} ROP rows (15-min)` : 'Loading...'}
          accent="#0EA5E9"
          info={{
            title: 'Monitored Radio Cells',
            items: [
              'Active 4G/5G radio sectors ingested into cell_kpis.',
              'ROP = 15-minute Result Output Period performance counter window.',
            ],
          }}
        />
        <KpiCard
          label="Active RAN Alerts"
          value={radio ? radio.alerts.toLocaleString() : '—'}
          sub={radio ? `${radio.critical_alerts} Critical · ${radio.high_alerts} High` : 'Loading...'}
          accent="#F43F5E"
          info={{
            title: 'Active RAN Alerts',
            items: [
              'Anomalous cell intervals logged in radio_alerts across outage, congestion, interference, and handover failure classes.',
            ],
          }}
        />
        <KpiCard
          label="Production Detector"
          value={radio?.best_f1 != null ? `F1 ${radio.best_f1.toFixed(3)}` : '—'}
          sub={
            radio
              ? `${radio.best_model} · PR-AUC ${radio.best_pr_auc?.toFixed(3) ?? '—'}`
              : 'Loading...'
          }
          accent="#10B981"
          info={{
            title: 'Production Detector Model',
            items: [
              'Top unsupervised detector selected by highest test F1 score on the unseen 4-day chronological split.',
              'F1 balances Precision and Recall; PR-AUC measures precision-recall area on rare ~2% faults.',
            ],
          }}
        />
        <KpiCard
          label="Enterprise Revenue"
          value={fmtCurrency(biz?.total_revenue)}
          sub={
            biz?.business_health != null
              ? `Health ${biz.business_health.toFixed(1)}/95 · GM ${biz.gross_margin?.toFixed(1) ?? '—'}%`
              : 'Synced from warehouse'
          }
          accent="#F59E0B"
          info={{
            title: 'Enterprise Revenue & Health',
            items: [
              'Total revenue, gross margin (GM), and composite business health score synced from operations_data and kpi_results.',
            ],
          }}
        />
      </div>

      {/* 4 Workspace Cards */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {workspaces.map((ws) => {
          const Icon = ws.icon
          return (
            <div
              key={ws.id}
              className="noc-card group relative flex flex-col justify-between overflow-hidden p-5 transition-colors hover:border-sky-500/40"
            >
              <div className="absolute inset-x-0 top-0 h-[3px]" style={{ backgroundColor: ws.accent }} />
              <div>
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span
                      className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-800 bg-slate-900/90"
                      style={{ color: ws.accent }}
                    >
                      <Icon className="h-4 w-4" />
                    </span>
                    <div>
                      <div className="font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-400">
                        {ws.code}
                      </div>
                      <div className="flex items-center gap-2">
                        <h3 className="text-base font-bold text-slate-50">{ws.title}</h3>
                        <InfoPopover title={ws.title} items={ws.info} />
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onNavigate(ws.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-700/80 bg-slate-900/90 px-3 py-1.5 text-xs font-semibold text-slate-200 transition-colors hover:border-sky-500 hover:bg-sky-500/15 hover:text-white"
                  >
                    Open
                    <ArrowUpRight className="h-3.5 w-3.5" />
                  </button>
                </div>

                <div className="mt-4 grid grid-cols-3 gap-2.5">
                  {ws.metrics.map((m) => (
                    <div
                      key={m.k}
                      className="rounded-lg border border-slate-800/80 bg-[#070D1B] px-3 py-2"
                    >
                      <div className="font-mono text-[10px] uppercase tracking-wider text-slate-500">{m.k}</div>
                      <div className="mt-0.5 truncate font-mono text-xs font-semibold text-slate-100">{m.v}</div>
                    </div>
                  ))}
                </div>
              </div>

              {ws.quickLinks && (
                <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-slate-800/70 pt-3">
                  {ws.quickLinks.map((ql) => (
                    <button
                      key={ql.tab}
                      type="button"
                      onClick={() => onNavigate(ql.tab)}
                      className="rounded-md border border-slate-800 bg-slate-900/70 px-2.5 py-1 font-mono text-[11px] text-slate-300 transition-colors hover:border-sky-500/50 hover:text-sky-300"
                    >
                      {ql.label}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )
        })}
      </div>

      {/* Compact Quick Action Rail */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: 'Inspect Cell Traces', icon: Activity, tab: 'telemetry' as NavTab },
          { label: 'Review Critical Alerts', icon: ShieldAlert, tab: 'triage' as NavTab },
          { label: 'CPU Hardware Latency', icon: Cpu, tab: 'benchmarks' as NavTab },
          { label: 'Query AI Co-Pilot', icon: Bot, tab: 'copilot' as NavTab },
        ].map((item) => {
          const Icon = item.icon
          return (
            <button
              key={item.label}
              type="button"
              onClick={() => onNavigate(item.tab)}
              className="noc-card flex items-center justify-between px-4 py-3 text-left transition-colors hover:border-sky-500/50 hover:bg-[#0F1930]"
            >
              <span className="flex items-center gap-2 text-xs font-semibold text-slate-200">
                <Icon className="h-3.5 w-3.5 text-sky-400" />
                {item.label}
              </span>
              <ArrowUpRight className="h-3.5 w-3.5 text-slate-500" />
            </button>
          )
        })}
      </div>
    </div>
  )
}
