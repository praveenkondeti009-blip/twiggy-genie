import { ORDER_FLOW, STATUS_LABELS } from '../lib/constants.js'
import { formatDateTime } from '../lib/format.js'

function stateFor(stage, index, order) {
  const cancelled = order.status === 'cancelled'
  const currentIndex = ORDER_FLOW.indexOf(order.status)
  const hasTimestamp = Boolean(order[`${stage}_at`])
  if (cancelled) return hasTimestamp ? 'done' : 'future'
  if (index < currentIndex) return 'done'
  if (index === currentIndex) return order.status === 'delivered' ? 'done' : 'current'
  return 'future'
}

function TimelineDot({ state }) {
  if (state === 'done') {
    return (
      <span className="absolute -left-[30px] top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-orange-500 text-[10px] font-bold text-white ring-4 ring-white">
        ✓
      </span>
    )
  }
  if (state === 'current') {
    return (
      <span className="absolute -left-[30px] top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-white ring-4 ring-white">
        <span className="h-3 w-3 animate-pulse rounded-full bg-orange-500" />
      </span>
    )
  }
  return (
    <span className="absolute -left-[30px] top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-white ring-4 ring-white">
      <span className="h-2.5 w-2.5 rounded-full bg-slate-200" />
    </span>
  )
}

export function OrderTimeline({ order }) {
  const cancelled = order.status === 'cancelled'

  return (
    <ol className="relative ml-3 space-y-5 border-l border-slate-200 pl-6">
      {ORDER_FLOW.map((stage, index) => {
        const state = stateFor(stage, index, order)
        const timestamp = order[`${stage}_at`]
        return (
          <li key={stage} className="relative">
            <TimelineDot state={state} />
            <p
              className={`text-sm font-semibold ${
                state === 'future' ? 'text-slate-400' : 'text-slate-900'
              }`}
            >
              {STATUS_LABELS[stage]}
            </p>
            {timestamp && <p className="text-xs text-slate-400">{formatDateTime(timestamp)}</p>}
          </li>
        )
      })}

      {cancelled && (
        <li className="relative">
          <span className="absolute -left-[30px] top-0.5 flex h-5 w-5 items-center justify-center rounded-full bg-rose-500 text-[10px] font-bold text-white ring-4 ring-white">
            ✕
          </span>
          <p className="text-sm font-semibold text-rose-700">Cancelled</p>
          {order.cancelled_at && (
            <p className="text-xs text-slate-400">{formatDateTime(order.cancelled_at)}</p>
          )}
        </li>
      )}
    </ol>
  )
}
