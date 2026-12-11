export interface OverviewData {
  auth_enforced: boolean
  radio: {
    cells: number
    total_rops: number
    alerts: number
    critical_alerts: number
    high_alerts: number
    best_model: string
    best_f1: number | null
    best_pr_auc: number | null
    best_recall: number | null
    explainer_mode: string
  }
  business: {
    ops_rows: number
    anomalies: number
    forecasts: number
    regions: number
    total_revenue: number | null
    gross_margin: number | null
    operating_margin: number | null
    business_health: number | null
  }
}

export interface TelemetryPoint {
  timestamp: string
  label: string
  traffic_gb: number
  active_users: number
  prb_utilization_pct: number
  drop_call_rate_pct: number
  handover_success_pct: number
  avg_sinr_db: number
  throughput_mbps: number
  alert_cause: string | null
  alert_score: number | null
  alert_explanation: string | null
}

export interface CellTelemetryResponse {
  cell_id: string
  window: '4d' | '14d'
  series: TelemetryPoint[]
  alerts: Array<{
    id: number
    timestamp: string
    anomaly_score: number
    severity: string
    likely_cause: string
    explanation: string
    next_check: string
  }>
}

export interface HeatmapResponse {
  cells: string[]
  hours: number[]
  matrix: number[][]
  max_count: number
}

export interface HotspotKPIComparison {
  kpi: string
  label: string
  unit: string
  observed_avg: number | null
  baseline_avg: number | null
  delta: number | null
  pct_diff: number | null
}

export interface HotspotAlertItem extends TriageAlert {
  raw_kpis: {
    avg_sinr_db: number
    prb_utilization_pct: number
    throughput_mbps: number
    drop_call_rate_pct: number
    handover_success_pct: number
    traffic_gb: number
    active_users: number
  } | null
}

export interface HotspotDetailResponse {
  cell_id: string
  hour: number
  alert_count: number
  max_network_count: number
  density_ratio: number
  heat_tier: 'none' | 'blue' | 'sky' | 'amber' | 'red'
  heat_label: string
  heat_color: string
  critical_count: number
  high_count: number
  dominant_cause: string | null
  cause_breakdown: Record<string, number>
  peak_score: number
  avg_score: number
  kpi_comparison: HotspotKPIComparison[]
  alerts: HotspotAlertItem[]
}

export interface TriageAlert {
  id: number
  timestamp: string
  cell_id: string
  model_name: string
  anomaly_score: number
  severity: string
  likely_cause: string
  top_kpis: Array<{
    kpi: string
    value: number
    baseline: number
    z_score: number
  }>
  explanation: string
  next_check: string
  explanation_source: string
}

export interface AlertsTriageResponse {
  total_alerts: number
  total_matching: number
  cause_counts: Record<string, number>
  distribution: Array<{ cause: string; Critical: number; High: number }>
  alerts: TriageAlert[]
}

export interface DetectorResult {
  model: string
  precision: number
  recall: number
  f1: number
  pr_auc: number
  roc_auc: number
  fit_time_sec: number
  per_type_recall: Record<string, number | null>
}

export interface HardwareResult {
  model: string
  fit_time_sec: number
  latency_50_p50_ms: number
  latency_50_p95_ms: number
  latency_1000_p50_ms: number
  latency_1000_p95_ms: number
  model_size_mb: number
  bundle_size_mb: number
  peak_mem_50_mb: number
  peak_mem_1000_mb: number
}

export interface BenchmarksResponse {
  primary: {
    dataset_source: string
    n_train: number
    n_test: number
    n_test_anomalies: number
    best_model: string
    results: DetectorResult[]
    cause_eval_detected?: { mode?: string }
  } | null
  public_lte: {
    dataset_source: string
    n_train: number
    n_test: number
    n_test_anomalies: number
    best_model: string
    results: DetectorResult[]
  } | null
  public_lte_source_url: string
  hardware: {
    generated_at_utc: string
    environment: {
      device: string
      cpu_model: string
      cpu_cores: number
      os: string
      python_version: string
      sklearn_version: string
    }
    n_train_rows: number
    n_features: number
    n_warmup: number
    n_repeats: number
    pipeline_size_mb: number
    results: HardwareResult[]
  } | null
  security: {
    api_auth_enforced: boolean
    max_batch_rows: number
    max_csv_mb: number
    controls: Array<{
      name: string
      status: string
      metric: string
      detail: string
    }>
  }
}

export interface ROPResultRow {
  cell_id: string
  timestamp: string
  anomaly_score: number
  threshold: number
  is_anomaly: boolean
  likely_cause: string | null
  explanation: string | null
  next_check: string | null
  top_contributing_kpis: Array<{ kpi: string; value: number; baseline: number; z_score: number }>
}

export interface ROPIngestOut {
  rop_id: string
  source: string
  model_name: string
  received_rows: number
  persisted_kpis: number
  anomalies_detected: number
  persisted_alerts: number
  webhook_dispatched: boolean
  latency_ms: number
  detected_schema?: string
  total_csv_rows?: number
  results: ROPResultRow[]
}

export interface BusinessExecutiveResponse {
  kpis: Array<{ name: string; value: number; mom_growth: number | null }>
  incident: {
    date: string
    metric: string
    severity: string
    confidence: number
    description: string
  } | null
  monthly: Array<{ month: string; revenue: number; costs: number; productivity: number }>
  regions: Array<{ region: string; revenue: number; costs: number; margin: number; logistics_delay: number }>
  heatmap: { departments: string[]; regions: string[]; values: number[][] } | null
}

export interface BusinessForecastResponse {
  metric: string
  model_version: string
  series: Array<{
    date: string
    historical: number | null
    predicted: number | null
    lower: number | null
    upper: number | null
    incident: number | null
  }>
  incidents: Array<{
    id: number
    date: string
    metric: string
    severity: string
    confidence: number
    description: string
  }>
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    try {
      const err = await res.json()
      if (err?.detail) msg = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail)
    } catch {
      // ignore parse failure
    }
    throw new Error(msg)
  }
  return res.json() as Promise<T>
}

export const api = {
  getOverview: () => fetchJson<OverviewData>('/api/overview'),
  getRadioCells: () => fetchJson<{ cells: string[]; default_cell: string | null }>('/api/radio/cells'),
  getCellTelemetry: (cellId: string, window: '4d' | '14d') =>
    fetchJson<CellTelemetryResponse>(`/api/radio/telemetry/${encodeURIComponent(cellId)}?window=${window}`),
  getHeatmap: () => fetchJson<HeatmapResponse>('/api/radio/heatmap'),
  getHotspotDetail: (cellId: string, hour: number) =>
    fetchJson<HotspotDetailResponse>(`/api/radio/hotspot/${encodeURIComponent(cellId)}/${hour}`),
  getAlerts: (params: { cell_id?: string; cause?: string; sort?: 'newest' | 'score'; limit?: number }) => {
    const qs = new URLSearchParams()
    if (params.cell_id) qs.set('cell_id', params.cell_id)
    if (params.cause) qs.set('cause', params.cause)
    if (params.sort) qs.set('sort', params.sort)
    if (params.limit) qs.set('limit', String(params.limit))
    return fetchJson<AlertsTriageResponse>(`/api/radio/alerts?${qs.toString()}`)
  },
  getBenchmarks: () => fetchJson<BenchmarksResponse>('/api/radio/benchmarks'),
  emitRop: (body: { cell_id: string; scenario: string; scope: 'all' | 'single'; webhook_url?: string }) =>
    fetchJson<ROPIngestOut>('/api/radio/emit-rop', { method: 'POST', body: JSON.stringify(body) }),
  streamPublicLte: () => fetchJson<ROPIngestOut>('/api/radio/stream-public-lte', { method: 'POST' }),
  uploadRadioCsv: (body: { filename: string; csv_text: string; max_rows: number; webhook_url?: string }) =>
    fetchJson<ROPIngestOut>('/api/radio/upload-csv', { method: 'POST', body: JSON.stringify(body) }),
  getCsvTemplate: () => fetchJson<{ filename: string; csv: string }>('/api/radio/csv-template'),
  askCopilot: (query: string) =>
    fetchJson<{ response: string; follow_ups: string[] }>('/api/copilot/ask', {
      method: 'POST',
      body: JSON.stringify({ query }),
    }),
  getBusinessExecutive: () => fetchJson<BusinessExecutiveResponse>('/api/business/executive'),
  getBusinessForecast: (metric: string) =>
    fetchJson<BusinessForecastResponse>(`/api/business/forecast?metric=${encodeURIComponent(metric)}`),
  exportExecutiveReport: () =>
    fetchJson<{ filename: string; markdown: string }>('/api/business/export-report', { method: 'POST' }),
}

export const CAUSE_META: Record<string, { label: string; color: string; badgeClass: string }> = {
  outage: { label: 'Outage', color: '#F43F5E', badgeClass: 'bg-rose-500/15 text-rose-300 border-rose-500/30' },
  congestion: { label: 'Congestion', color: '#F59E0B', badgeClass: 'bg-amber-500/15 text-amber-300 border-amber-500/30' },
  interference: { label: 'Interference', color: '#A855F7', badgeClass: 'bg-purple-500/15 text-purple-300 border-purple-500/30' },
  handover_failure: { label: 'Handover Failure', color: '#06B6D4', badgeClass: 'bg-cyan-500/15 text-cyan-300 border-cyan-500/30' },
  unusual_activity: { label: 'Unusual Activity', color: '#FB7185', badgeClass: 'bg-pink-500/15 text-pink-300 border-pink-500/30' },
}

export const KPI_OPTIONS: Array<{ key: keyof TelemetryPoint; label: string; unit: string }> = [
  { key: 'avg_sinr_db', label: 'Average SINR', unit: 'dB' },
  { key: 'prb_utilization_pct', label: 'PRB Utilization', unit: '%' },
  { key: 'throughput_mbps', label: 'DL Throughput', unit: 'Mbps' },
  { key: 'drop_call_rate_pct', label: 'Drop Call Rate', unit: '%' },
  { key: 'handover_success_pct', label: 'Handover Success', unit: '%' },
  { key: 'traffic_gb', label: 'Traffic Volume', unit: 'GB' },
  { key: 'active_users', label: 'Active UEs', unit: 'UEs' },
]
