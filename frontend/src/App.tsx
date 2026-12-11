import { useCallback, useEffect, useState } from 'react'
import {
  Activity,
  BarChart3,
  Bot,
  Cpu,
  LayoutGrid,
  Radio,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
} from 'lucide-react'
import { InfoPopover } from './components/InfoPopover'
import { api, type OverviewData } from './lib/api'
import { BenchmarksPage } from './pages/BenchmarksPage'
import { CopilotPage } from './pages/CopilotPage'
import { ExecutivePage } from './pages/ExecutivePage'
import { ForecastPage } from './pages/ForecastPage'
import { HotspotDetailPage } from './pages/HotspotDetailPage'
import { HubPage, type NavTab } from './pages/HubPage'
import { StreamPage } from './pages/StreamPage'
import { TelemetryPage } from './pages/TelemetryPage'
import { TriagePage } from './pages/TriagePage'

interface TabSpec {
  id: NavTab
  group: 'OVERVIEW' | 'RADIO NETWORK SUITE' | 'ENTERPRISE INTELLIGENCE'
  label: string
  title: string
  icon: typeof LayoutGrid
  info: string[]
}

const TABS: TabSpec[] = [
  {
    id: 'hub',
    group: 'OVERVIEW',
    label: 'Workspace Hub',
    title: 'Workspace Hub',
    icon: LayoutGrid,
    info: [
      'Unified launcher displaying live SQL database metrics across 4G/5G RAN monitoring, AI Co-Pilot, Executive BI, and Prophet Forecasting.',
      'Click any workspace card or left-rail item to open its dedicated view.',
    ],
  },
  {
    id: 'telemetry',
    group: 'RADIO NETWORK SUITE',
    label: '01 · Cell Telemetry',
    title: 'Cell Telemetry & Signal Health',
    icon: Activity,
    info: [
      'Inspect 15-minute cell KPI traces, color-coded anomaly markers, 4 correlated sector signatures, and the network-wide Cell × Hour alert heatmap.',
      'All metrics are streamed live from the SQLite/PostgreSQL cell_kpis and radio_alerts tables.',
    ],
  },
  {
    id: 'triage',
    group: 'RADIO NETWORK SUITE',
    label: '02 · Alert Triage',
    title: 'Incident Triage & Root-Cause Queue',
    icon: ShieldAlert,
    info: [
      'Filter detected RAN incidents by cell, classified fault class (Outage, Congestion, Interference, Handover Failure), or anomaly score.',
      'Each triage card provides top-3 KPI z-score deviations, a plain-English diagnosis, and the recommended field verification step.',
    ],
  },
  {
    id: 'stream',
    group: 'RADIO NETWORK SUITE',
    label: '03 · Live ROP Stream',
    title: 'Live 15-Minute ROP Stream & Connectors',
    icon: Radio,
    info: [
      'Emit simulated 15-min ROP batches, stream real operator data from the public 33-cell 4G LTE dataset, or upload custom operator CSVs directly into POST /ingest/rop.',
      'Auto-detects canonical 7-KPI CSVs, public 4G LTE OSS exports, and lettered ROP tables with SSRF-guarded optional HTTPS webhooks.',
    ],
  },
  {
    id: 'benchmarks',
    group: 'RADIO NETWORK SUITE',
    label: '04 · ML & Hardware',
    title: 'ML Benchmark, Public LTE & CPU Hardware',
    icon: Cpu,
    info: [
      'Side-by-side chronological evaluation of all 4 unsupervised anomaly detectors, honest validation on public 33-cell 4G LTE data, real CPU-only latency/size/memory measurements, and active security controls.',
    ],
  },
  {
    id: 'copilot',
    group: 'ENTERPRISE INTELLIGENCE',
    label: 'AI Co-Pilot',
    title: 'Unified AI Co-Pilot',
    icon: Bot,
    info: [
      'Natural-language SQL intelligence spanning both the 4G/5G Radio Network tables and the Enterprise Business data warehouse.',
      'Zero fabricated values — every response is computed directly from live database queries.',
    ],
  },
  {
    id: 'executive',
    group: 'ENTERPRISE INTELLIGENCE',
    label: 'Executive BI',
    title: 'Executive Operational Intelligence',
    icon: BarChart3,
    info: [
      'Corporate revenue vs. operational cost trends, regional operating margins, and department × region productivity heatmaps.',
    ],
  },
  {
    id: 'forecast',
    group: 'ENTERPRISE INTELLIGENCE',
    label: 'Forecast & Control',
    title: 'Prophet Forecasting & Incident Logs',
    icon: TrendingUp,
    info: [
      '30-day Prophet multi-metric forecasts with 95% confidence intervals, Isolation Forest business incident logs, and Markdown report export.',
    ],
  },
]

const GROUPS: TabSpec['group'][] = ['OVERVIEW', 'RADIO NETWORK SUITE', 'ENTERPRISE INTELLIGENCE']

const VALID_TABS: NavTab[] = ['hub', 'telemetry', 'triage', 'stream', 'benchmarks', 'copilot', 'executive', 'forecast']

function parseInitialHotspot(): { cell: string; hour: number } | null {
  const params = new URLSearchParams(window.location.search)
  if (params.get('view') !== 'hotspot') return null
  const cell = params.get('cell')?.trim()
  const hourNum = Number(params.get('hour'))
  if (!cell || !Number.isInteger(hourNum) || hourNum < 0 || hourNum > 23) return null
  return { cell, hour: hourNum }
}

function parseInitialTab(): NavTab {
  if (parseInitialHotspot()) return 'telemetry'
  const t = new URLSearchParams(window.location.search).get('tab') as NavTab | null
  return t && VALID_TABS.includes(t) ? t : 'hub'
}

export function App() {
  const [hotspot, setHotspot] = useState<{ cell: string; hour: number } | null>(() => parseInitialHotspot())
  const [activeTab, setActiveTab] = useState<NavTab>(() => parseInitialTab())
  const [overview, setOverview] = useState<OverviewData | null>(null)
  const [refreshTick, setRefreshTick] = useState(0)

  const selectTab = (tab: NavTab) => {
    setHotspot(null)
    setActiveTab(tab)
    const nextUrl = tab === 'hub' ? '/' : `/?tab=${tab}`
    window.history.replaceState({}, '', nextUrl)
  }

  useEffect(() => {
    if (hotspot) {
      const hh = String(hotspot.hour).padStart(2, '0')
      document.title = `${hotspot.cell} @ ${hh}:00 UTC · Hotspot Forensics`
    } else {
      document.title = 'Telecom RAN & Business AI Platform'
    }
  }, [hotspot])

  const loadOverview = useCallback(() => {
    api.getOverview().then(setOverview).catch(() => {})
  }, [])

  useEffect(() => {
    loadOverview()
  }, [loadOverview, refreshTick])

  const currentTab = TABS.find((t) => t.id === activeTab) || TABS[0]

  return (
    <div className="flex min-h-screen bg-[#050811] text-slate-100">
      {/* Persistent Left Navigation Rail */}
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-[#15203A] bg-[#070C18] md:flex">
        {/* Brand */}
        <div className="flex items-center gap-2.5 border-b border-[#15203A] px-4 py-4">
          <div className="flex flex-col gap-[3px]">
            <span className="h-[3px] w-4 -skew-x-12 rounded-sm bg-sky-500" />
            <span className="h-[3px] w-4 -skew-x-12 rounded-sm bg-sky-400" />
            <span className="h-[3px] w-4 -skew-x-12 rounded-sm bg-cyan-300" />
          </div>
          <div className="min-w-0">
            <div className="truncate text-sm font-extrabold tracking-tight text-slate-50">
              Telecom RAN <span className="text-sky-400">&amp; AI</span>
            </div>
            <div className="font-mono text-[9.5px] uppercase tracking-widest text-slate-500">
              Operations Platform
            </div>
          </div>
        </div>

        {/* Grouped Navigation */}
        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
          {GROUPS.map((group) => (
            <div key={group}>
              <div className="mb-1.5 px-2.5 font-mono text-[9.5px] font-bold uppercase tracking-[0.14em] text-slate-500">
                {group}
              </div>
              <div className="space-y-0.5">
                {TABS.filter((t) => t.group === group).map((tab) => {
                  const Icon = tab.icon
                  const isActive = tab.id === activeTab
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => selectTab(tab.id)}
                      className={`flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-xs font-medium transition-colors ${
                        !hotspot && isActive
                          ? 'border border-sky-500/35 bg-sky-500/15 text-sky-300 font-semibold'
                          : 'border border-transparent text-slate-400 hover:bg-slate-900/80 hover:text-slate-100'
                      }`}
                    >
                      <Icon className={`h-3.5 w-3.5 shrink-0 ${!hotspot && isActive ? 'text-sky-400' : 'text-slate-500'}`} />
                      <span className="truncate">{tab.label}</span>
                    </button>
                  )
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* Bottom Status */}
        <div className="border-t border-[#15203A] p-3">
          <div className="rounded-lg border border-slate-800/80 bg-[#0A1120] px-3 py-2 font-mono text-[10px]">
            <div className="flex items-center gap-1.5 text-emerald-400">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              <span>{(overview?.radio.best_model || 'lof_novelty').toUpperCase()} ONLINE</span>
            </div>
            <div className="mt-1 text-slate-500">
              {overview?.auth_enforced ? 'X-API-Key Enforced' : 'Local Dev · FastAPI'}
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Compact Top Header Bar */}
        <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-[#15203A] bg-[#060B16]/90 px-5 py-3 backdrop-blur-md">
          <div className="flex items-center gap-2.5">
            {/* Mobile Tab Select */}
            <select
              value={activeTab}
              onChange={(e) => selectTab(e.target.value as NavTab)}
              className="rounded-lg border border-slate-700 bg-[#0A1224] px-2 py-1 text-xs text-slate-100 md:hidden"
            >
              {TABS.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.label}
                </option>
              ))}
            </select>

            <h1 className="text-base font-bold tracking-tight text-slate-50 sm:text-lg">
              {hotspot
                ? `Hotspot Forensics · ${hotspot.cell} @ ${String(hotspot.hour).padStart(2, '0')}:00 UTC`
                : currentTab.title}
            </h1>
            <InfoPopover
              title={
                hotspot
                  ? `Hotspot Forensics (${hotspot.cell} · ${String(hotspot.hour).padStart(2, '0')}:00 UTC)`
                  : currentTab.title
              }
              items={
                hotspot
                  ? [
                      'Shows why this cell × hour slot triggered its heatmap severity color (Red ≥ 75% of network peak).',
                      'Compares observed RF counters against the cell-hour normal baseline and lists every flagged 15-min ROP incident.',
                    ]
                  : currentTab.info
              }
              size="md"
            />
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden items-center gap-1.5 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 font-mono text-[10.5px] font-semibold text-emerald-300 sm:inline-flex">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              {(overview?.radio.best_model || 'lof_novelty').toUpperCase()}
            </span>
            <span className="hidden rounded-md border border-sky-500/30 bg-sky-500/10 px-2.5 py-1 font-mono text-[10.5px] font-semibold text-sky-300 lg:inline-flex">
              {overview?.auth_enforced ? 'API KEY ENFORCED' : 'LOCAL DEV'}
            </span>
            <button
              type="button"
              onClick={() => setRefreshTick((n) => n + 1)}
              title="Refresh live data"
              className="inline-flex items-center justify-center rounded-lg border border-slate-800 bg-[#0B1222] p-1.5 text-slate-400 transition-colors hover:border-sky-500/50 hover:text-sky-300"
            >
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
        </header>

        {/* Active View */}
        <main className="mx-auto w-full max-w-[1460px] flex-1 px-5 py-5" key={`${hotspot ? `hs-${hotspot.cell}-${hotspot.hour}` : activeTab}-${refreshTick}`}>
          {hotspot ? (
            <HotspotDetailPage
              cellId={hotspot.cell}
              hour={hotspot.hour}
              onOpenTelemetry={() => selectTab('telemetry')}
            />
          ) : (
            <>
              {activeTab === 'hub' && <HubPage overview={overview} onNavigate={selectTab} />}
              {activeTab === 'telemetry' && <TelemetryPage overview={overview} />}
              {activeTab === 'triage' && <TriagePage />}
              {activeTab === 'stream' && <StreamPage onDataUpdated={loadOverview} />}
              {activeTab === 'benchmarks' && <BenchmarksPage />}
              {activeTab === 'copilot' && <CopilotPage />}
              {activeTab === 'executive' && <ExecutivePage />}
              {activeTab === 'forecast' && <ForecastPage />}
            </>
          )}
        </main>
      </div>
    </div>
  )
}
export default App
