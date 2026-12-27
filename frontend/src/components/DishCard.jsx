import { Badge } from './Badge.jsx'
import { SpiceDots, VegBadge } from './DishMeta.jsx'
import { formatEta, formatRupees } from '../lib/format.js'

export function DishCard({ dish, onAdd, adding = false, showRestaurant = false, compact = false }) {
  return (
    <div
      className={`flex flex-col rounded-2xl border border-slate-200 bg-white shadow-sm ${compact ? 'p-3' : 'p-4'}`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <VegBadge vegType={dish.veg_type} />
            {dish.jain_friendly && <Badge tone="green">Jain</Badge>}
          </div>
          <h3 className="mt-1 font-semibold text-slate-900">{dish.name}</h3>
          {showRestaurant && dish.restaurant_name && (
            <p className="text-xs text-slate-500">{dish.restaurant_name}</p>
          )}
        </div>
        <div className="shrink-0 text-right">
          <div className="font-bold text-slate-900">{formatRupees(dish.price)}</div>
          <div className="text-xs text-slate-400">★ {Number(dish.rating || 0).toFixed(1)}</div>
        </div>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500">
        <span className="inline-flex items-center gap-1.5">
          Spice <SpiceDots level={dish.spice_level} />
        </span>
        {dish.eta_minutes != null && <Badge tone="orange">{formatEta(dish.eta_minutes)}</Badge>}
        {dish.prep_minutes != null && <span>{dish.prep_minutes} min prep</span>}
      </div>

      {Array.isArray(dish.allergens) && dish.allergens.length > 0 && (
        <p className="mt-2 text-xs font-medium text-amber-700">
          Contains: {dish.allergens.join(', ')}
        </p>
      )}

      {onAdd && (
        <button
          type="button"
          disabled={adding}
          onClick={() => onAdd(dish)}
          className="mt-3 inline-flex items-center justify-center rounded-xl bg-orange-500 px-3 py-2 text-sm font-semibold text-white transition hover:bg-orange-600 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {adding ? 'Adding…' : 'Add to cart'}
        </button>
      )}
    </div>
  )
}
