import { Badge } from './Badge.jsx'
import { CUISINE_STYLES, DEFAULT_CUISINE_STYLE } from '../lib/constants.js'
import { formatEta } from '../lib/format.js'

function priceBandSymbol(band) {
  const n = Math.max(1, Math.min(4, Number(band) || 1))
  return '₹'.repeat(n)
}

export function RestaurantCard({ restaurant, onOpen, children }) {
  const style = CUISINE_STYLES[restaurant.cuisine] || DEFAULT_CUISINE_STYLE
  const dishes = restaurant.matching_dishes || []

  return (
    <div className="flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm transition hover:shadow-md">
      <div className={`relative flex h-24 items-center justify-center bg-gradient-to-br ${style.gradient}`}>
        <span className="text-4xl drop-shadow-sm">{style.emoji}</span>
        <span className="absolute left-3 top-3">
          <Badge tone={restaurant.is_open ? 'green' : 'red'}>
            {restaurant.is_open ? 'Open' : 'Closed'}
          </Badge>
        </span>
        <span className="absolute right-3 top-3 inline-flex items-center gap-1 rounded-full bg-white/90 px-2 py-0.5 text-xs font-semibold text-slate-800">
          ★ {Number(restaurant.rating || 0).toFixed(1)}
        </span>
      </div>

      <div className="flex flex-1 flex-col p-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="font-semibold text-slate-900">{restaurant.name}</h3>
          <span className="shrink-0 text-xs font-semibold text-emerald-700">
            {priceBandSymbol(restaurant.price_band)}
          </span>
        </div>
        <p className="mt-0.5 text-xs text-slate-500">
          {restaurant.cuisine}
          {restaurant.city ? ` · ${restaurant.city}` : ''}
        </p>
        {restaurant.description && (
          <p className="mt-2 line-clamp-2 text-sm text-slate-600">{restaurant.description}</p>
        )}

        <div className="mt-3 flex flex-wrap items-center gap-2">
          {restaurant.eta_minutes != null && (
            <Badge tone="orange">🛵 {formatEta(restaurant.eta_minutes)}</Badge>
          )}
          {restaurant.dish_count != null && <Badge>{restaurant.dish_count} dishes</Badge>}
          {typeof restaurant.matching_dish_count === 'number' && (
            <Badge tone="amber">{restaurant.matching_dish_count} matches</Badge>
          )}
        </div>

        {dishes.length > 0 && (
          <ul className="mt-3 space-y-1.5 border-t border-slate-100 pt-3">
            {dishes.slice(0, 3).map((dish) => (
              <li key={dish.id} className="flex items-center justify-between gap-2 text-sm">
                <span className="truncate text-slate-700">{dish.name}</span>
                <span className="shrink-0 text-xs font-medium text-slate-500">
                  ₹{dish.price}
                </span>
              </li>
            ))}
          </ul>
        )}

        {children}

        {onOpen && (
          <button
            type="button"
            onClick={() => onOpen(restaurant.id)}
            className="mt-3 w-full rounded-xl bg-orange-50 px-3 py-2 text-sm font-semibold text-orange-700 transition hover:bg-orange-100"
          >
            View menu
          </button>
        )}
      </div>
    </div>
  )
}
