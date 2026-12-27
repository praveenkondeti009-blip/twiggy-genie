import { useState } from 'react'
import { Badge } from './Badge.jsx'
import { EmptyState } from './EmptyState.jsx'

function StatusPill({ status }) {
  if (status === 'running') {
    return (
      <Badge tone="amber">
        <span className="tg-dot">●</span> running
      </Badge>
    )
  }
  if (status === 'ok') return <Badge tone="green">✓ ok</Badge>
  if (status === 'blocked') return <Badge tone="red">blocked</Badge>
  return <Badge tone="red">✕ error</Badge>
}

export function ToolActivityPanel({ events = [], streaming = false }) {
  const [openId, setOpenId] = useState(null)

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
        <h2 className="text-sm font-bold text-slate-900">MCP tool activity</h2>
        {streaming && <Badge tone="amber">live</Badge>}
      </div>

      {events.length === 0 ? (
        <EmptyState
          emoji="🔧"
          title="No tool calls yet"
          description="Every MCP tool the Genie uses will show up here with its status."
        />
      ) : (
        <ul className="tg-scroll flex-1 divide-y divide-slate-100 overflow-y-auto">
          {events.map((event) => (
            <li key={event.id} className="px-4 py-2.5">
              <button
                type="button"
                onClick={() => setOpenId((current) => (current === event.id ? null : event.id))}
                className="flex w-full items-center justify-between gap-2 text-left"
              >
                <span className="flex min-w-0 items-center gap-2">
                  <span className="truncate font-mono text-xs font-semibold text-slate-700">
                    {event.tool}
                  </span>
                  <StatusPill status={event.status} />
                </span>
                <span className="shrink-0 text-xs text-slate-400">
                  {event.duration_ms != null ? `${event.duration_ms} ms` : ''}
                </span>
              </button>
              {event.error_code && (
                <p className="mt-1 font-mono text-xs text-rose-600">{event.error_code}</p>
              )}
              {openId === event.id && (
                <pre className="tg-scroll mt-2 max-h-48 overflow-auto rounded-lg bg-slate-900 p-2 text-[11px] leading-relaxed text-slate-100">
                  {JSON.stringify(
                    {
                      tool: event.tool,
                      args: event.args ?? null,
                      status: event.status,
                      duration_ms: event.duration_ms ?? null,
                      error_code: event.error_code ?? null,
                    },
                    null,
                    2,
                  )}
                </pre>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
