import { useState } from 'react'
import { Badge } from './Badge.jsx'
import { VegBadge } from './DishMeta.jsx'
import { Button } from './Button.jsx'
import { formatRupees, formatTime } from '../lib/format.js'
import { useCountdown } from '../hooks/useCountdown.js'

function MoneyRow({ label, value, strong = false }) {
  return (
    <div className="flex items-center justify-between text-sm">
      <span className={strong ? 'font-semibold text-slate-900' : 'text-slate-500'}>{label}</span>
      <span className={strong ? 'font-bold text-slate-900' : 'text-slate-700'}>
        {formatRupees(value)}
      </span>
    </div>
  )
}

function formatValidationLabel(validation) {
  if (validation.message && validation.message.trim().toLowerCase() !== 'ok') {
    return validation.message
  }
  const rawRule = String(validation.rule || 'check')
  const [kind, detail] = rawRule.split(':')
  const labels = {
    restaurant_availability: 'Restaurant open',
    diet_allergen: detail ? `Diet & allergens (${detail})` : 'Diet & allergens',
    budget: 'Budget check',
  }
  const label = labels[kind] || kind.replace(/_/g, ' ')
  return `${label}: ${validation.ok ? 'OK' : 'Failed'}`
}

export function OrderPreviewCard({ preview, pending, onConfirm, onReject, onEdit, busy = false }) {
  const [armExtra, setArmExtra] = useState(false)
  const expiresAt = pending?.expires_at || preview?.expires_at || null
  const remaining = useCountdown(expiresAt)

  if (!preview) return null

  const expired = remaining !== null && remaining <= 0
  const requiresExtra = Boolean(pending?.requires_extra_approval ?? preview.requires_extra_approval)
  const hasPending = Boolean(pending)
  const canPlace = preview.can_place !== false && hasPending && !expired
  const validations = preview.validations || []

  return (
    <div className="rounded-2xl border border-orange-200 bg-orange-50/60 p-4 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-slate-900">Order preview</h3>
        {hasPending && !expired && (
          <Badge tone="amber">Awaiting your confirmation</Badge>
        )}
        {expired && <Badge tone="red">Preview expired</Badge>}
      </div>

      <p className="mt-1 text-sm text-slate-600">
        {preview.restaurant_name}
        {preview.restaurant_city ? ` · ${preview.restaurant_city}` : ''}
        {preview.eta_minutes != null ? ` · ${preview.eta_minutes} min ETA` : ''}
      </p>

      <ul className="mt-3 divide-y divide-orange-200/70 rounded-xl bg-white/70">
        {(preview.items || []).map((line) => (
          <li key={line.dish_id} className="flex items-center justify-between gap-3 px-3 py-2">
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <VegBadge vegType={line.veg_type} />
              </div>
              <p className="truncate text-sm font-medium text-slate-800">
                {line.name || line.dish_name}
              </p>
              <p className="text-xs text-slate-400">
                {line.quantity} × {formatRupees(line.unit_price)}
              </p>
            </div>
            <span className="shrink-0 text-sm font-semibold text-slate-800">
              {formatRupees(line.line_total)}
            </span>
          </li>
        ))}
      </ul>

      <div className="mt-3 space-y-1">
        <MoneyRow label="Subtotal" value={preview.subtotal} />
        <MoneyRow label="Delivery fee" value={preview.delivery_fee} />
        <MoneyRow label="Platform fee" value={preview.platform_fee} />
        <MoneyRow label="Tax" value={preview.tax_amount} />
        <div className="border-t border-orange-200/70 pt-1">
          <MoneyRow label="Total" value={preview.total_amount} strong />
        </div>
      </div>

      {preview.delivery_address && (
        <p className="mt-2 text-xs text-slate-500">Deliver to: {preview.delivery_address}</p>
      )}

      {validations.length > 0 && (
        <ul className="mt-3 space-y-1">
          {validations.map((validation) => (
            <li key={validation.rule} className="flex items-start gap-2 text-xs">
              <span className={validation.ok ? 'text-emerald-600' : 'text-rose-600'}>
                {validation.ok ? '✓' : '✕'}
              </span>
              <span className="text-slate-600">{formatValidationLabel(validation)}</span>
            </li>
          ))}
        </ul>
      )}

      {requiresExtra && !expired && (
        <div className="mt-3 rounded-xl bg-amber-100 px-3 py-2 text-xs font-medium text-amber-800">
          This order is above the high-value threshold ({formatRupees(preview.total_amount)}). A
          second, explicit confirmation is required before it can be placed.
        </div>
      )}

      {hasPending && !expired && expiresAt && remaining !== null && (
        <p className="mt-2 text-xs text-slate-500">
          Confirmation expires in {Math.max(0, remaining)}s ({formatTime(expiresAt)}).
        </p>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        {canPlace && !(requiresExtra && !armExtra) && (
          <Button
            variant="primary"
            loading={busy}
            onClick={() => onConfirm?.(requiresExtra)}
          >
            {requiresExtra ? 'Confirm & approve' : 'Confirm order'}
          </Button>
        )}

        {canPlace && requiresExtra && !armExtra && (
          <Button variant="primary" onClick={() => setArmExtra(true)}>
            Confirm order
          </Button>
        )}

        {hasPending && !expired && (
          <Button variant="secondary" onClick={onReject} disabled={busy}>
            Reject
          </Button>
        )}

        <Button variant="ghost" onClick={onEdit} disabled={busy}>
          Edit cart
        </Button>
      </div>

      {!canPlace && !expired && !hasPending && (
        <p className="mt-3 text-xs font-medium text-rose-700">
          This order can’t be placed yet — resolve the checks above, then ask me to preview again.
        </p>
      )}
    </div>
  )
}
