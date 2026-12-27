import { useEffect, useState } from 'react'
import { AppLayout } from '../components/AppLayout.jsx'
import { Badge } from '../components/Badge.jsx'
import { Button } from '../components/Button.jsx'
import { DishCard } from '../components/DishCard.jsx'
import { EmptyState } from '../components/EmptyState.jsx'
import { ErrorAlert } from '../components/Form.jsx'
import { getMenu, getRestaurant } from '../api/endpoints.js'
import { useCart } from '../context/cartStore.js'
import { useRouter } from '../router/routerStore.js'
import { CUISINE_STYLES, DEFAULT_CUISINE_STYLE } from '../lib/constants.js'

function priceBandSymbol(band) {
  const n = Math.max(1, Math.min(4, Number(band) || 1))
  return '₹'.repeat(n)
}

export function RestaurantMenuPage({ restaurantId }) {
  const { navigate } = useRouter()
  const cart = useCart()
  const [restaurant, setRestaurant] = useState(null)
  const [dishes, setDishes] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [addingId, setAddingId] = useState(null)
  const [addedId, setAddedId] = useState(null)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)
    ;(async () => {
      try {
        const [detail, menu] = await Promise.all([
          getRestaurant(restaurantId),
          getMenu(restaurantId),
        ])
        if (!active) return
        setRestaurant(detail)
        setDishes(menu.items || [])
      } catch (err) {
        if (active) setError(err.message)
      } finally {
        if (active) setLoading(false)
      }
    })()
    return () => {
      active = false
    }
  }, [restaurantId])

  const addDish = async (dish) => {
    setAddingId(dish.id)
    setError(null)
    try {
      await cart.add(dish.id, 1)
      setAddedId(dish.id)
      setTimeout(() => setAddedId((current) => (current === dish.id ? null : current)), 1200)
    } catch (err) {
      setError(err.message)
    } finally {
      setAddingId(null)
    }
  }

  if (loading) {
    return (
      <AppLayout>
        <p className="text-sm text-slate-400">Loading menu…</p>
      </AppLayout>
    )
  }

  if (!restaurant) {
    return (
      <AppLayout>
        <div className="mx-auto max-w-2xl space-y-4">
          {error && <ErrorAlert>{error}</ErrorAlert>}
          <EmptyState
            emoji="🔍"
            title="Restaurant not found"
            description="We couldn't find that restaurant."
            action={<Button onClick={() => navigate('/browse')}>Back to browse</Button>}
          />
        </div>
      </AppLayout>
    )
  }

  const style = CUISINE_STYLES[restaurant.cuisine] || DEFAULT_CUISINE_STYLE

  return (
    <AppLayout>
      <div className="space-y-6">
        <button
          type="button"
          onClick={() => navigate('/browse')}
          className="text-sm font-medium text-orange-600 hover:underline"
        >
          ← Back to browse
        </button>

        <div className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">
          <div className={`relative flex h-36 items-center justify-center bg-gradient-to-br ${style.gradient}`}>
            <span className="text-6xl drop-shadow">{style.emoji}</span>
            <span className="absolute left-4 top-4">
              <Badge tone={restaurant.is_open ? 'green' : 'red'}>
                {restaurant.is_open ? 'Open now' : 'Closed'}
              </Badge>
            </span>
            <span className="absolute right-4 top-4 inline-flex items-center gap-1 rounded-full bg-white/90 px-2.5 py-1 text-sm font-semibold text-slate-800">
              ★ {Number(restaurant.rating || 0).toFixed(1)}
            </span>
          </div>
          <div className="p-5">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h1 className="text-2xl font-bold text-slate-900">{restaurant.name}</h1>
                <p className="mt-0.5 text-sm text-slate-500">
                  {restaurant.cuisine}
                  {restaurant.city ? ` · ${restaurant.city}` : ''}
                </p>
              </div>
              <span className="shrink-0 text-sm font-semibold text-emerald-700">
                {priceBandSymbol(restaurant.price_band)}
              </span>
            </div>
            {restaurant.description && (
              <p className="mt-3 text-sm text-slate-600">{restaurant.description}</p>
            )}
            <div className="mt-4 flex flex-wrap gap-2">
              {restaurant.eta_minutes != null && (
                <Badge tone="orange">🛵 {restaurant.eta_minutes} min</Badge>
              )}
              {restaurant.dish_count != null && <Badge>{restaurant.dish_count} dishes</Badge>}
              {restaurant.open_hours && <Badge tone="blue">{restaurant.open_hours}</Badge>}
            </div>
          </div>
        </div>

        {error && <ErrorAlert>{error}</ErrorAlert>}

        <div className="flex items-center justify-between gap-3">
          <h2 className="text-lg font-bold text-slate-900">Menu</h2>
          {!restaurant.is_open && (
            <span className="text-sm font-medium text-rose-600">Currently closed — ordering disabled</span>
          )}
        </div>

        {dishes.length === 0 ? (
          <EmptyState
            emoji="🍽️"
            title="No dishes listed"
            description="This restaurant has no dishes matching your preferences right now."
          />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {dishes.map((dish) => (
              <DishCard
                key={dish.id}
                dish={dish}
                onAdd={restaurant.is_open ? addDish : undefined}
                adding={addingId === dish.id}
              />
            ))}
          </div>
        )}

        {addedId && (
          <p className="fixed bottom-6 left-1/2 -translate-x-1/2 rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white shadow-lg">
            Added to cart
          </p>
        )}
      </div>
    </AppLayout>
  )
}
