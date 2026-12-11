import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ExternalLink, Info, X } from 'lucide-react'

export interface InfoPopoverProps {
  title: string
  items: string[]
  link?: { label: string; href: string }
  align?: 'left' | 'right'
  size?: 'xs' | 'sm' | 'md'
}

export function InfoPopover({ title, items, link, align = 'left', size = 'sm' }: InfoPopoverProps) {
  const [open, setOpen] = useState(false)
  const [coords, setCoords] = useState<{ top: number; left: number; width: number }>({
    top: 0,
    left: 0,
    width: 340,
  })
  const btnRef = useRef<HTMLButtonElement>(null)
  const popRef = useRef<HTMLDivElement>(null)

  const updatePosition = () => {
    const btn = btnRef.current
    if (!btn) return
    const rect = btn.getBoundingClientRect()
    const vw = window.innerWidth
    const vh = window.innerHeight
    const popW = Math.min(360, vw - 24)
    const popH = popRef.current?.offsetHeight || 220

    let left = align === 'right' ? rect.right - popW : rect.left
    if (left + popW > vw - 12) left = vw - popW - 12
    if (left < 12) left = 12

    let top = rect.bottom + 8
    if (top + popH > vh - 12 && rect.top - popH - 8 > 12) {
      top = rect.top - popH - 8
    }

    setCoords({ top, left, width: popW })
  }

  useLayoutEffect(() => {
    if (open) updatePosition()
  }, [open, align])

  useEffect(() => {
    if (!open) return
    const onPointerDown = (e: MouseEvent) => {
      const target = e.target as Node
      if (
        btnRef.current &&
        !btnRef.current.contains(target) &&
        popRef.current &&
        !popRef.current.contains(target)
      ) {
        setOpen(false)
      }
    }
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false)
    }
    const onScrollOrResize = () => updatePosition()

    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    window.addEventListener('resize', onScrollOrResize)
    window.addEventListener('scroll', onScrollOrResize, true)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
      window.removeEventListener('resize', onScrollOrResize)
      window.removeEventListener('scroll', onScrollOrResize, true)
    }
  }, [open])

  const sizeClass =
    size === 'md' ? 'h-6 w-6' : size === 'xs' ? 'h-4 w-4' : 'h-5 w-5'
  const iconClass =
    size === 'md' ? 'h-3.5 w-3.5' : size === 'xs' ? 'h-2.5 w-2.5' : 'h-3 w-3'

  return (
    <>
      <button
        ref={btnRef}
        type="button"
        onClick={(e) => {
          e.stopPropagation()
          setOpen((v) => !v)
        }}
        aria-label={`Info: ${title}`}
        aria-expanded={open}
        title={title}
        className={`inline-flex shrink-0 items-center justify-center rounded-full border transition-colors ${
          open
            ? 'border-sky-400/80 bg-sky-500/25 text-sky-300'
            : 'border-slate-700/80 bg-slate-900/80 text-slate-400 hover:border-sky-500/70 hover:text-sky-300'
        } ${sizeClass}`}
      >
        <Info className={iconClass} />
      </button>

      {open &&
        createPortal(
          <div
            ref={popRef}
            style={{ top: coords.top, left: coords.left, width: coords.width }}
            onClick={(e) => e.stopPropagation()}
            className="fixed z-[9999] rounded-xl border border-sky-500/35 bg-[#091224]/98 p-4 shadow-2xl shadow-black/80 backdrop-blur-md"
          >
            <div className="mb-2.5 flex items-center justify-between gap-2 border-b border-slate-800 pb-2">
              <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-sky-400">
                {title}
              </span>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded p-0.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
                aria-label="Close"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
            <ul className="space-y-1.5 text-xs leading-relaxed text-slate-300">
              {items.map((line, i) => (
                <li key={i} className="flex gap-2">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-sky-400" />
                  <span>{line}</span>
                </li>
              ))}
            </ul>
            {link && (
              <a
                href={link.href}
                target="_blank"
                rel="noreferrer"
                className="mt-3 inline-flex items-center gap-1.5 font-mono text-[11px] text-sky-400 hover:text-sky-300 hover:underline"
              >
                <span>{link.label}</span>
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </div>,
          document.body
        )}
    </>
  )
}
