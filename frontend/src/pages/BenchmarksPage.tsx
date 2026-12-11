import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ShieldCheck } from 'lucide-react'
import { InfoPopover } from '../components/InfoPopover'
import { KpiCard } from '../components/KpiCard'
import { SectionHeader } from '../components/SectionHeader'
import { api, type BenchmarksResponse } from '../lib/api'
import { getFaultInfo, METRIC_GLOSSARY, MODEL_GLOSSARY } from '../lib/glossary'

function fmtOpt(val: number | null | undefined): string {
  return val != null ? val.toFixed(4) : 'N/A'
}

export function BenchmarksPage() {
  const [data, setData] = useState<BenchmarksResponse | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api
      .getBenchmarks()
      .then(setData)
      .finally(() => setLoading(false))
  }, [])

  if (loading || !data) {
    return <div className="noc-card py-12 text-center font-mono text-xs text-slate-500">Loading benchmark telemetry…</div>
  }

  const primary = data.primary
  const pubLte = data.public_lte
  const hw = data.hardware
  const bestModel = primary?.best_model || 'lof_novelty'

  const recallChart = ['outage', 'congestion', 'interference', 'handover_failure'].map((atype) => {
    const row: Record<string, string | number> = {
      fault: atype.replace('_', ' ').replace(/\b\w/g, (c) => c.toUpperCase()),
    }
    for (const r of primary?.results || []) {
      row[r.model] = Number((r.per_type_recall[atype] ?? 0).toFixed(4))
    }
    return row
  })

  const hwRows = hw?.results || []
  const prodHw = hwRows.find((r) => r.model === bestModel) || hwRows[0]
  const latChart = hwRows.map((r) => ({
    model: r.model,
    '50-Cell p50 (ms)': r.latency_50_p50_ms,
    '1,000-Cell p50 (ms)': r.latency_1000_p50_ms,
  }))
  const memChart = hwRows.map((r) => ({
    model: r.model,
    'Model Size (MB)': r.model_size_mb,
    'Peak Mem 1K-Cell (MB)': r.peak_mem_1000_mb,
  }))

  return (
    <div className="space-y-6">
      {/* 1. Primary 50-Cell Benchmark */}
      {primary && (
        <section>
          <SectionHeader
            title="1. Primary Detector Benchmark · 50 Cells (2.0% Faults)"
            info={{
              title: 'Primary Chronological Benchmark',
              items: [
                `Dataset: ${primary.dataset_source} — ${primary.n_train.toLocaleString()} train rows (Days 1–10) / ${primary.n_test.toLocaleString()} unseen test rows (Days 11–14; ${primary.n_test_anomalies} true anomalies).`,
                'All scalers, cell-hour baselines, and decision thresholds are fitted strictly on training data with zero test leakage.',
                'Offline template explainer mode does not report circular cause-match percentages.',
              ],
            }}
          />

          <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <KpiCard
              label="Selected Model"
              value={primary.best_model}
              sub={`F1 ${primary.results[0]?.f1.toFixed(4)} · PR-AUC ${primary.results[0]?.pr_auc.toFixed(4)}`}
              accent="#0EA5E9"
              info={MODEL_GLOSSARY[primary.best_model]}
            />
            <KpiCard
              label="Train Split"
              value={primary.n_train.toLocaleString()}
              sub="Days 1–10 · Leak-free fit"
              accent="#10B981"
              info={{
                title: 'Leak-Free Training Split',
                items: ['Strictly the first 10 chronological days (48,000 rows); all cell-hour baselines, scalers, and thresholds fit here only.'],
              }}
            />
            <KpiCard
              label="Unseen Test Split"
              value={primary.n_test.toLocaleString()}
              sub={`${primary.n_test_anomalies} true anomalies (2.0%)`}
              accent="#F59E0B"
              info={{
                title: 'Chronological Test Split',
                items: ['Unseen final 4 days (19,200 rows) with 384 injected labelled faults (~2.0%) across outage, congestion, interference, and handover failure.'],
              }}
            />
            <KpiCard
              label="Explainer Mode"
              value={(primary.cause_eval_detected?.mode || 'template').toUpperCase()}
              sub="Offline KPI rules · LLM optional"
              accent="#06B6D4"
              info={{
                title: 'Alert Explanation Mode',
                items: [
                  'Offline template mode uses deterministic KPI-grounded rules.',
                  'Match rate is intentionally omitted in template mode to avoid circular evaluation; pass --use-llm with Gemini/Bedrock credentials for live LLM scoring.',
                ],
              }}
            />
          </div>

          <div className="noc-card overflow-x-auto">
            <table className="noc-table w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-[#1A2744]">
                  <th className="px-4 py-2.5">Model</th>
                  <th className="px-3 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      Precision <InfoPopover {...METRIC_GLOSSARY.precision} size="xs" align="right" />
                    </span>
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      Recall <InfoPopover {...METRIC_GLOSSARY.recall} size="xs" align="right" />
                    </span>
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      F1 <InfoPopover {...METRIC_GLOSSARY.f1} size="xs" align="right" />
                    </span>
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      PR-AUC <InfoPopover {...METRIC_GLOSSARY.pr_auc} size="xs" align="right" />
                    </span>
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      ROC-AUC <InfoPopover {...METRIC_GLOSSARY.roc_auc} size="xs" align="right" />
                    </span>
                  </th>
                  <th className="px-3 py-2.5 text-right">Fit (s)</th>
                  <th className="px-3 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      Outage <InfoPopover {...getFaultInfo('outage')} size="xs" align="right" />
                    </span>
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      Congestion <InfoPopover {...getFaultInfo('congestion')} size="xs" align="right" />
                    </span>
                  </th>
                  <th className="px-3 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      Interference <InfoPopover {...getFaultInfo('interference')} size="xs" align="right" />
                    </span>
                  </th>
                  <th className="px-4 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      HO Fail <InfoPopover {...getFaultInfo('handover_failure')} size="xs" align="right" />
                    </span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#131F38] font-mono">
                {primary.results.map((r, idx) => (
                  <tr key={r.model} className="hover:bg-slate-900/50">
                    <td className="px-4 py-2.5 font-semibold text-slate-100">
                      <span className="inline-flex items-center gap-1.5">
                        {r.model}
                        {MODEL_GLOSSARY[r.model] && <InfoPopover {...MODEL_GLOSSARY[r.model]} size="xs" />}
                        {idx === 0 && (
                          <span className="rounded border border-emerald-500/30 bg-emerald-500/15 px-1.5 py-0.5 text-[9.5px] font-bold text-emerald-300">
                            BEST
                          </span>
                        )}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{r.precision.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{r.recall.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-right font-semibold text-sky-400">{r.f1.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-right text-emerald-400">{r.pr_auc.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{r.roc_auc.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-400">{r.fit_time_sec.toFixed(2)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{fmtOpt(r.per_type_recall.outage)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{fmtOpt(r.per_type_recall.congestion)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{fmtOpt(r.per_type_recall.interference)}</td>
                    <td className="px-4 py-2.5 text-right text-slate-300">{fmtOpt(r.per_type_recall.handover_failure)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="noc-card mt-3 p-4">
            <div className="mb-2 flex items-center justify-between">
              <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-slate-300">
                Recall by Fault Class
              </span>
            </div>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={recallChart} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="#16223D" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="fault" tick={{ fill: '#9CB0CE', fontSize: 11 }} stroke="#1A2744" />
                  <YAxis domain={[0, 1.05]} tick={{ fill: '#7C93B8', fontSize: 11 }} stroke="#1A2744" width={40} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#081020',
                      borderColor: '#1E2E4D',
                      borderRadius: 8,
                      fontSize: 12,
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="lof_novelty" fill="#0EA5E9" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="rolling_zscore" fill="#10B981" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="isolation_forest" fill="#F59E0B" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Bar dataKey="mlp_autoencoder" fill="#A855F7" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </section>
      )}

      {/* 2. Real Public 4G LTE Validation */}
      {pubLte && (
        <section>
          <SectionHeader
            title="2. Public Operator Validation · 33 4G LTE Cells"
            info={{
              title: 'Public 4G LTE Real-Data Finding',
              items: [
                `Evaluated on ${(pubLte.n_train + pubLte.n_test).toLocaleString()} rows of real operator data from a public 33-cell 4G LTE dataset (${pubLte.n_train.toLocaleString()} train / ${pubLte.n_test.toLocaleString()} test).`,
                'The operator Unusual label occurs in 27.5% of intervals (frequent regime shifts rather than rare ~2% tail faults) and has no fault-type subclasses (per-type recall = N/A).',
                'Demonstrates why high-prevalence operational labels require supervised classifiers while unsupervised detectors excel at rare ~2% tail faults.',
              ],
              link: {
                label: 'Source: NetworkPerformanceAnalysis data/train.csv',
                href: data.public_lte_source_url,
              },
            }}
          />

          <div className="mb-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <KpiCard
              label="Total Public LTE Rows"
              value={(pubLte.n_train + pubLte.n_test).toLocaleString()}
              sub="33 Cells · Public 4G LTE Dataset"
              accent="#0EA5E9"
            />
            <KpiCard
              label="Label Prevalence"
              value="27.5%"
              sub={`${pubLte.n_test_anomalies.toLocaleString()} / ${pubLte.n_test.toLocaleString()} test rows`}
              accent="#F59E0B"
            />
            <KpiCard
              label="Top PR-AUC"
              value={Math.max(...pubLte.results.map((r) => r.pr_auc)).toFixed(4)}
              sub="Unsupervised on 27.5% label"
              accent="#A855F7"
            />
            <KpiCard
              label="Fault Subclasses"
              value="N/A"
              sub="Binary Unusual label only"
              accent="#64748B"
            />
          </div>

          <div className="noc-card overflow-x-auto">
            <table className="noc-table w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-[#1A2744]">
                  <th className="px-4 py-2.5">Model</th>
                  <th className="px-3 py-2.5 text-right">Precision</th>
                  <th className="px-3 py-2.5 text-right">Recall</th>
                  <th className="px-3 py-2.5 text-right">F1</th>
                  <th className="px-3 py-2.5 text-right">PR-AUC</th>
                  <th className="px-3 py-2.5 text-right">ROC-AUC</th>
                  <th className="px-4 py-2.5 text-right">Fault-Type Recall</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#131F38] font-mono">
                {pubLte.results.map((r) => (
                  <tr key={r.model} className="hover:bg-slate-900/50">
                    <td className="px-4 py-2.5 font-semibold text-slate-100">{r.model}</td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{r.precision.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{r.recall.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-right font-semibold text-sky-400">{r.f1.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-right text-amber-400">{r.pr_auc.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{r.roc_auc.toFixed(4)}</td>
                    <td className="px-4 py-2.5 text-right text-slate-500">N/A (no fault types)</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* 3. CPU-Only Hardware Benchmark */}
      {hw && prodHw && (
        <section>
          <SectionHeader
            title="3. CPU-Only Hardware Benchmark · Latency, Model Size & Peak Memory"
            info={{
              title: 'Hardware Benchmark Protocol',
              items: [
                `Measured strictly on ${hw.environment.device} (${hw.environment.cpu_model}, ${hw.environment.cpu_cores} logical cores, ${hw.environment.os}).`,
                `Runtime: Python ${hw.environment.python_version} · scikit-learn ${hw.environment.sklearn_version}.`,
                `Protocol: ${hw.n_warmup} warmup + ${hw.n_repeats} timed detector.predict(X) calls per batch on ${hw.n_train_rows.toLocaleString()}-row fitted models (${hw.n_features} features).`,
                `Sizes measured via uncompressed joblib.dump (shared pipeline: ${hw.pipeline_size_mb.toFixed(4)} MB); memory via tracemalloc peak heap allocation.`,
              ],
            }}
          />

          <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <KpiCard
              label="Compute Device"
              value={hw.environment.cpu_model}
              sub={`CPU-only · ${hw.environment.cpu_cores} cores`}
              accent="#0EA5E9"
              info={{
                title: 'CPU-Only Benchmark Device',
                items: [
                  `${hw.environment.device} · ${hw.environment.os}`,
                  `Python ${hw.environment.python_version} · scikit-learn ${hw.environment.sklearn_version}`,
                ],
              }}
            />
            <KpiCard
              label={`${prodHw.model} · 1K-Cell ROP`}
              value={`${prodHw.latency_1000_p50_ms.toFixed(2)} ms`}
              sub={`p95 ${prodHw.latency_1000_p95_ms.toFixed(2)} ms · 50-cell ${prodHw.latency_50_p50_ms.toFixed(2)} ms`}
              accent="#10B981"
              info={METRIC_GLOSSARY.latency}
            />
            <KpiCard
              label="Serialized Bundle Size"
              value={`${prodHw.bundle_size_mb.toFixed(2)} MB`}
              sub={`Model ${prodHw.model_size_mb.toFixed(2)} MB + Pipe ${hw.pipeline_size_mb.toFixed(2)} MB`}
              accent="#F59E0B"
              info={METRIC_GLOSSARY.model_size}
            />
            <KpiCard
              label="Peak Inference Memory"
              value={`${prodHw.peak_mem_1000_mb.toFixed(2)} MB`}
              sub={`1,000-cell ROP · 50-cell ${prodHw.peak_mem_50_mb.toFixed(3)} MB`}
              accent="#06B6D4"
              info={METRIC_GLOSSARY.peak_memory}
            />
          </div>

          <div className="noc-card overflow-x-auto">
            <table className="noc-table w-full border-collapse text-left">
              <thead>
                <tr className="border-b border-[#1A2744]">
                  <th className="px-4 py-2.5">Model</th>
                  <th className="px-3 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      50-Cell p50 (ms) <InfoPopover {...METRIC_GLOSSARY.latency} size="xs" align="right" />
                    </span>
                  </th>
                  <th className="px-3 py-2.5 text-right">50-Cell p95 (ms)</th>
                  <th className="px-3 py-2.5 text-right">1,000-Cell p50 (ms)</th>
                  <th className="px-3 py-2.5 text-right">1,000-Cell p95 (ms)</th>
                  <th className="px-3 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      Model Size (MB) <InfoPopover {...METRIC_GLOSSARY.model_size} size="xs" align="right" />
                    </span>
                  </th>
                  <th className="px-3 py-2.5 text-right">Peak Mem 50-Cell (MB)</th>
                  <th className="px-4 py-2.5 text-right">
                    <span className="inline-flex items-center justify-end gap-1">
                      Peak Mem 1K-Cell (MB) <InfoPopover {...METRIC_GLOSSARY.peak_memory} size="xs" align="right" />
                    </span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#131F38] font-mono">
                {hwRows.map((r) => (
                  <tr key={r.model} className="hover:bg-slate-900/50">
                    <td className="px-4 py-2.5 font-semibold text-slate-100">{r.model}</td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{r.latency_50_p50_ms.toFixed(3)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-400">{r.latency_50_p95_ms.toFixed(3)}</td>
                    <td className="px-3 py-2.5 text-right font-semibold text-sky-400">{r.latency_1000_p50_ms.toFixed(3)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-400">{r.latency_1000_p95_ms.toFixed(3)}</td>
                    <td className="px-3 py-2.5 text-right text-amber-400">{r.model_size_mb.toFixed(4)}</td>
                    <td className="px-3 py-2.5 text-right text-slate-300">{r.peak_mem_50_mb.toFixed(4)}</td>
                    <td className="px-4 py-2.5 text-right text-emerald-400">{r.peak_mem_1000_mb.toFixed(4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-3 grid grid-cols-1 gap-3 lg:grid-cols-2">
            <div className="noc-card p-4">
              <div className="mb-2 font-mono text-[11px] font-semibold uppercase tracking-wider text-slate-300">
                CPU Inference Latency (p50 ms)
              </div>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={latChart} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#16223D" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="model" tick={{ fill: '#9CB0CE', fontSize: 10 }} stroke="#1A2744" />
                    <YAxis tick={{ fill: '#7C93B8', fontSize: 10 }} stroke="#1A2744" width={40} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#081020', borderColor: '#1E2E4D', borderRadius: 8, fontSize: 11 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 10.5 }} />
                    <Bar dataKey="50-Cell p50 (ms)" fill="#06B6D4" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="1,000-Cell p50 (ms)" fill="#0EA5E9" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="noc-card p-4">
              <div className="mb-2 font-mono text-[11px] font-semibold uppercase tracking-wider text-slate-300">
                Serialized Size &amp; Peak Inference Memory (MB)
              </div>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={memChart} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid stroke="#16223D" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="model" tick={{ fill: '#9CB0CE', fontSize: 10 }} stroke="#1A2744" />
                    <YAxis tick={{ fill: '#7C93B8', fontSize: 10 }} stroke="#1A2744" width={40} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#081020', borderColor: '#1E2E4D', borderRadius: 8, fontSize: 11 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 10.5 }} />
                    <Bar dataKey="Model Size (MB)" fill="#F59E0B" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    <Bar dataKey="Peak Mem 1K-Cell (MB)" fill="#10B981" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </section>
      )}

      {/* 4. Security Controls Scorecard */}
      <section>
        <SectionHeader
          title="4. Security Controls & Production Posture"
          info={{
            title: 'Active Security Hardening',
            items: [
              'All defenses are enforced inside app/radio/security.py and verified by tests/test_security.py.',
              'Click the (i) icon on any control card for implementation details.',
            ],
          }}
        />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {data.security.controls.map((ctrl) => (
            <div key={ctrl.name} className="noc-card relative overflow-hidden p-4">
              <div className="absolute inset-x-0 top-0 h-[2.5px] bg-emerald-500/80" />
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 font-mono text-[10.5px] font-semibold uppercase tracking-wider text-slate-300">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                  {ctrl.name}
                </span>
                <InfoPopover title={ctrl.name} items={[ctrl.detail]} align="right" />
              </div>
              <div className="mt-2.5 flex items-baseline justify-between">
                <span className="font-mono text-base font-bold text-slate-100">{ctrl.metric}</span>
                <span
                  className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-bold ${
                    ctrl.status === 'ACTIVE' || ctrl.status === 'ENFORCED'
                      ? 'border-emerald-500/30 bg-emerald-500/15 text-emerald-300'
                      : 'border-sky-500/30 bg-sky-500/15 text-sky-300'
                  }`}
                >
                  {ctrl.status}
                </span>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
