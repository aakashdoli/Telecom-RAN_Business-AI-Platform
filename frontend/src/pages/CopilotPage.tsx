import { useState } from 'react'
import { Bot, Send, Sparkles, User } from 'lucide-react'
import { InfoPopover } from '../components/InfoPopover'
import { api } from '../lib/api'

interface Message {
  role: 'user' | 'assistant'
  content: string
  followUps?: string[]
}

const QUICK_PROMPTS = [
  'Give me a radio network status overview',
  'Tell me about CELL_027',
  'Compare radio anomaly detector models',
  'Explain recent radio interference alerts',
  'What is driving our highest operational costs?',
  'Which region has the best operating margin?',
]

function renderFormattedText(text: string) {
  const lines = text.split('\n')
  const blocks: Array<{ type: 'table'; rows: string[][] } | { type: 'line'; text: string }> = []
  let i = 0
  while (i < lines.length) {
    if (lines[i].trim().startsWith('|') && i + 1 < lines.length && lines[i + 1].includes('---')) {
      const tableRows: string[][] = []
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        if (!/^\|[\s:|-]+\|$/.test(lines[i].trim())) {
          tableRows.push(
            lines[i]
              .trim()
              .slice(1, -1)
              .split('|')
              .map((c) => c.trim())
          )
        }
        i += 1
      }
      blocks.push({ type: 'table', rows: tableRows })
    } else {
      blocks.push({ type: 'line', text: lines[i] })
      i += 1
    }
  }

  return (
    <div className="space-y-1.5 text-[13px] leading-relaxed text-slate-200">
      {blocks.map((b, idx) => {
        if (b.type === 'table' && b.rows.length > 0) {
          const [header, ...body] = b.rows
          return (
            <div key={idx} className="my-2 overflow-x-auto rounded-lg border border-slate-800">
              <table className="noc-table w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-slate-800">
                    {header.map((h, hi) => (
                      <th key={hi} className="px-3 py-1.5">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 font-mono text-xs">
                  {body.map((row, ri) => (
                    <tr key={ri}>
                      {row.map((cell, ci) => (
                        <td key={ci} className="px-3 py-1.5 text-slate-300">
                          {cell.replace(/`/g, '')}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        }
        if (b.type === 'line') {
          if (!b.text.trim()) return <div key={idx} className="h-1" />
          const clean = b.text.replace(/^>\s?/, '')
          const isQuote = b.text.trim().startsWith('>')
          const htmlParts = clean.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
          return (
            <p
              key={idx}
              className={
                isQuote
                  ? 'border-l-2 border-sky-500/50 pl-3 text-xs text-slate-300'
                  : ''
              }
            >
              {htmlParts.map((part, pi) => {
                if (part.startsWith('**') && part.endsWith('**')) {
                  return (
                    <strong key={pi} className="font-semibold text-slate-50">
                      {part.slice(2, -2)}
                    </strong>
                  )
                }
                if (part.startsWith('`') && part.endsWith('`')) {
                  return (
                    <code
                      key={pi}
                      className="rounded bg-slate-800/90 px-1.5 py-0.5 font-mono text-[11px] text-sky-300"
                    >
                      {part.slice(1, -1)}
                    </code>
                  )
                }
                return <span key={pi}>{part}</span>
              })}
            </p>
          )
        }
        return null
      })}
    </div>
  )
}

export function CopilotPage() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)

  const submitQuery = async (q: string) => {
    const trimmed = q.trim()
    if (!trimmed || busy) return
    setMessages((prev) => [...prev, { role: 'user', content: trimmed }])
    setInput('')
    setBusy(true)
    try {
      const res = await api.askCopilot(trimmed)
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: res.response, followUps: res.follow_ups },
      ])
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `Error querying Co-Pilot: ${e instanceof Error ? e.message : String(e)}`,
        },
      ])
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex h-[calc(100vh-9.5rem)] flex-col gap-3">
      {/* Quick Prompt Chips */}
      <div className="flex flex-wrap items-center gap-1.5">
        <InfoPopover
          title="Co-Pilot Live SQL Sources"
          items={[
            'Radio prompts query cell_kpis, radio_alerts, and reports/radio_eval.json.',
            'Enterprise prompts query operations_data, kpi_results, and anomaly_logs.',
            'Click any prompt chip below or type your own cell ID (e.g., CELL_001), fault class, or region.',
          ]}
        />
        {QUICK_PROMPTS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            onClick={() => submitQuery(prompt)}
            className="inline-flex items-center gap-1.5 rounded-full border border-slate-800 bg-[#0B1222] px-3 py-1 text-xs text-slate-300 transition-colors hover:border-sky-500/60 hover:text-sky-300"
          >
            <Sparkles className="h-3 w-3 text-sky-400" />
            {prompt}
          </button>
        ))}
      </div>

      {/* Chat Feed */}
      <div className="noc-card flex-1 space-y-4 overflow-y-auto p-4">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-center">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl border border-sky-500/30 bg-sky-500/10 text-sky-400">
              <Bot className="h-5 w-5" />
            </div>
            <div className="font-mono text-xs font-semibold uppercase tracking-wider text-slate-300">
              RAN + Enterprise SQL Co-Pilot Ready
            </div>
          </div>
        ) : (
          messages.map((m, idx) => (
            <div key={idx} className={`flex gap-3 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              {m.role === 'assistant' && (
                <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-sky-500/30 bg-sky-500/10 text-sky-400">
                  <Bot className="h-3.5 w-3.5" />
                </div>
              )}
              <div
                className={`max-w-3xl rounded-xl border px-4 py-3 ${
                  m.role === 'user'
                    ? 'border-sky-500/40 bg-sky-600/20 text-slate-100'
                    : 'border-slate-800 bg-[#070D1B]'
                }`}
              >
                {m.role === 'user' ? (
                  <p className="text-sm text-slate-100">{m.content}</p>
                ) : (
                  <>
                    {renderFormattedText(m.content)}
                    {m.followUps && m.followUps.length > 0 && (
                      <div className="mt-3 flex flex-wrap gap-1.5 border-t border-slate-800/80 pt-2.5">
                        {m.followUps.map((f) => (
                          <button
                            key={f}
                            type="button"
                            onClick={() => submitQuery(f)}
                            className="rounded-md border border-slate-800 bg-slate-900/90 px-2.5 py-1 text-[11px] text-sky-300 hover:border-sky-500/60"
                          >
                            {f}
                          </button>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>
              {m.role === 'user' && (
                <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-slate-700 bg-slate-800 text-slate-300">
                  <User className="h-3.5 w-3.5" />
                </div>
              )}
            </div>
          ))
        )}
        {busy && <div className="font-mono text-xs text-sky-400">Querying SQL warehouse…</div>}
      </div>

      {/* Input Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          submitQuery(input)
        }}
        className="flex gap-2"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about cells, fault classes, detector models, revenue, or operating margins…"
          className="flex-1 rounded-xl border border-slate-700 bg-[#0B1222] px-4 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus:border-sky-500 focus:outline-none"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="inline-flex items-center gap-2 rounded-xl bg-sky-600 px-5 py-2.5 text-xs font-semibold text-white transition-colors hover:bg-sky-500 disabled:opacity-50"
        >
          <Send className="h-3.5 w-3.5" />
          Send
        </button>
      </form>
    </div>
  )
}
