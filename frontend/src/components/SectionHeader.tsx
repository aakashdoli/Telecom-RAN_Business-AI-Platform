import type { ReactNode } from 'react'
import { InfoPopover, type InfoPopoverProps } from './InfoPopover'

interface SectionHeaderProps {
  title: string
  info?: Omit<InfoPopoverProps, 'size'>
  right?: ReactNode
}

export function SectionHeader({ title, info, right }: SectionHeaderProps) {
  return (
    <div className="mb-3 mt-6 flex flex-wrap items-center justify-between gap-2 border-b border-[#172440] pb-2 first:mt-0">
      <div className="flex items-center gap-2">
        <h2 className="font-mono text-[11px] font-bold uppercase tracking-[0.13em] text-sky-400">{title}</h2>
        {info && <InfoPopover {...info} />}
      </div>
      {right && <div className="flex items-center gap-2">{right}</div>}
    </div>
  )
}
