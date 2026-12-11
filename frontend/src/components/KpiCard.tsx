import { InfoPopover, type InfoPopoverProps } from './InfoPopover'

interface KpiCardProps {
  label: string
  value: string
  sub?: string
  accent?: string
  badge?: { text: string; tone: 'emerald' | 'rose' | 'amber' | 'sky' }
  info?: Omit<InfoPopoverProps, 'size'>
}

const BADGE_TONES = {
  emerald: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  rose: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  amber: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  sky: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
}

export function KpiCard({ label, value, sub, accent = '#0EA5E9', badge, info }: KpiCardProps) {
  return (
    <div className="noc-card relative overflow-hidden px-4 py-3.5">
      <div className="absolute inset-x-0 top-0 h-[2.5px]" style={{ backgroundColor: accent }} />
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[10.5px] font-semibold uppercase tracking-[0.11em] text-slate-400">
          {label}
        </span>
        <div className="flex items-center gap-1.5">
          {badge && (
            <span
              className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${BADGE_TONES[badge.tone]}`}
            >
              {badge.text}
            </span>
          )}
          {info && <InfoPopover {...info} align="right" />}
        </div>
      </div>
      <div className="mt-2 font-mono text-2xl font-bold tracking-tight text-slate-50">{value}</div>
      {sub && <div className="mt-1 text-xs text-slate-400">{sub}</div>}
    </div>
  )
}
