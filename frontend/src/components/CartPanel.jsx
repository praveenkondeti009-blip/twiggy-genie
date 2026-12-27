import { Badge } from './Badge.jsx'
import { Button } from './Button.jsx'
import { VegBadge } from './DishMeta.jsx'
import { EmptyState } from './EmptyState.jsx'
import { formatRupees } from '../lib/format.js'
import { DIET_LABELS } from '../lib/constants.js'

function TotalRow({ label, value, strong = false }) {
  return (
    <div className="flex items-center justify-between text-sm">
      <span className={strong ? 'font-semibold text-slate-900' : 'text-slate-500'}>{label}</span>
      <span className={strong ? 'font-bold text-slate-900' : 'text-slate-700'}>{value}</span>
    </div>
  )
}

export function CartPanel({
  cart,
  user,
  busy = false,
  onUpdateQuantity,
  onRemove,
  onClear,
  onBrowse,
  onReview,
}) {
  const items = cart?.items || []
  const total = cart?.total_amount || 0
  const budget = user?.budget ?? null
  const overBudget = budget != null && total > budget

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-bold text-slate-900">Your cart</h2>
          {items.length > 0 && <Badge tone="orange">{cart.item_count ?? items.length}</Badge>}
        </div>
        {items.length > 0 && (
          <button
            type="button"
            onClick={onClear}
            disabled={busy}
            className="text-xs font-medium text-slate-400 transition hover:text-rose-600 disabled:opacity-50"
          >
            Clear
          </button>
        )}
      </div>

      {items.length === 0 ? (
        <EmptyState
          emoji="🛒"
          title="Your cart is empty"
          description="Ask the Genie for something, or browse restaurants to add dishes."
          action={
            onBrowse ? (
              <Button variant="secondary" size="sm" onClick={onBrowse}>
                Browse restaurants
              </Button>
            ) : null
          }
        />
      ) : (
        <div className="tg-scroll flex-1 overflow-y-auto px-4 py-3">
          {cart?.restaurant_name && (
            <p className="mb-2 text-xs font-medium text-slate-500">{cart.restaurant_name}</p>
          )}
          <ul className="space-y-3">
            {items.map((item) => (
              <li key={item.dish_id} className="flex items-start gap-2">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1.5">
                    <VegBadge vegType={item.veg_type} />
                  </div>
                  <p className="truncate text-sm font-medium text-slate-800">{item.name}</p>
                  <p className="text-xs text-slate-400">{formatRupees(item.unit_price)} each</p>
                </div>
                <div className="flex shrink-0 flex-col items-end gap-1">
                  <span className="text-sm font-semibold text-slate-800">
                    {formatRupees(item.line_total)}
                  </span>
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onUpdateQuantity(item.dish_id, item.quantity - 1)}
                      className="flex h-6 w-6 items-center justify-center rounded-md border border-slate-200 text-slate-600 transition hover:bg-slate-50 disabled:opacity-50"
                      aria-label={`Decrease ${item.name}`}
                    >
                      −
                    </button>
                    <span className="w-6 text-center text-sm font-medium text-slate-800">
                      {item.quantity}
                    </span>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onUpdateQuantity(item.dish_id, item.quantity + 1)}
                      className="flex h-6 w-6 items-center justify-center rounded-md border border-slate-200 text-slate-600 transition hover:bg-slate-50 disabled:opacity-50"
                      aria-label={`Increase ${item.name}`}
                    >
                      +
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onRemove(item.dish_id)}
                      className="ml-1 flex h-6 w-6 items-center justify-center rounded-md text-slate-300 transition hover:bg-rose-50 hover:text-rose-600 disabled:opacity-50"
                      aria-label={`Remove ${item.name}`}
                    >
                      ✕
                    </button>
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {items.length > 0 && (
        <div className="border-t border-slate-100 px-4 py-3">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            {user?.diet && <Badge tone="green">{DIET_LABELS[user.diet] || user.diet}</Badge>}
            {(user?.allergens || []).length > 0 && (
              <Badge tone="amber">No {user.allergens.join(', ')}</Badge>
            )}
            {cart?.eta_minutes != null && <Badge tone="orange">🛵 {cart.eta_minutes} min</Badge>}
          </div>

          <div className="space-y-1">
            <TotalRow label="Subtotal" value={formatRupees(cart.subtotal)} />
            <TotalRow label="Delivery fee" value={formatRupees(cart.delivery_fee)} />
            <TotalRow label="Platform fee" value={formatRupees(cart.platform_fee)} />
            <TotalRow label="Tax" value={formatRupees(cart.tax_amount)} />
            <div className="border-t border-slate-100 pt-1">
              <TotalRow label="Total" value={formatRupees(total)} strong />
            </div>
          </div>

          {budget != null && (
            <div
              className={`mt-2 rounded-xl px-3 py-2 text-xs font-medium ${
                overBudget ? 'bg-rose-50 text-rose-700' : 'bg-emerald-50 text-emerald-700'
              }`}
            >
              {overBudget
                ? `Over budget by ${formatRupees(total - budget)} (budget ${formatRupees(budget)})`
                : `Within budget · ${formatRupees(budget - total)} left of ${formatRupees(budget)}`}
            </div>
          )}

          {onReview && (
            <Button className="mt-3 w-full" onClick={onReview} disabled={busy}>
              Review order with Genie
            </Button>
          )}
        </div>
      )}
    </div>
  )
}
