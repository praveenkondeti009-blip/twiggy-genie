import { useState } from 'react'
import { Badge } from './Badge.jsx'
import { ToolResultCards } from './ToolResultCards.jsx'

/** Renders a persisted "tool" transcript message: status chip + inline result cards. */
export function ToolMessage({ message, onOpenRestaurant, onAddDish, addingId }) {
  const [open, setOpen] = useState(false)
  const meta = message.data || {}
  const ok = meta.ok !== false
  const toolName = message.tool_name || meta.tool || 'tool'
  const payload = meta.data && typeof meta.data === 'object' ? meta.data : null

  return (
    <div className="my-2 pl-9">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1 text-left transition hover:bg-slate-200"
      >
        <span className="font-mono text-xs font-semibold text-slate-600">{toolName}</span>
        <Badge tone={ok ? 'green' : 'red'}>{ok ? 'ok' : meta.error_code || 'error'}</Badge>
        {meta.duration_ms != null && (
          <span className="text-xs text-slate-400">{meta.duration_ms} ms</span>
        )}
      </button>

      {open && (
        <pre className="tg-scroll mt-2 max-h-48 max-w-full overflow-auto rounded-lg bg-slate-900 p-2 text-[11px] leading-relaxed text-slate-100">
          {JSON.stringify(
            {
              tool: toolName,
              args: meta.args ?? null,
              ok,
              error_code: meta.error_code ?? null,
            },
            null,
            2,
          )}
        </pre>
      )}

      <ToolResultCards
        toolName={toolName}
        payload={payload}
        onOpenRestaurant={onOpenRestaurant}
        onAddDish={onAddDish}
        addingId={addingId}
      />
    </div>
  )
}
