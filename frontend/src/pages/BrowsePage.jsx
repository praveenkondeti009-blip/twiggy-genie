import { useEffect, useRef, useState } from 'react'
import { AppLayout } from '../components/AppLayout.jsx'
import { Button } from '../components/Button.jsx'
import { DishCard } from '../components/DishCard.jsx'
import { EmptyState } from '../components/EmptyState.jsx'
import { ErrorAlert, FormField, Select, TextInput } from '../components/Form.jsx'
import { RestaurantCard } from '../components/RestaurantCard.jsx'
import { listRestaurants, searchDishes } from '../api/endpoints.js'
import { useAuth } from '../context/authStore.js'
import { useCart } from '../context/cartStore.js'
import { useRouter } from '../router/routerStore.js'
import { CITIES, CUISINES, DIETS, DIET_LABELS } from '../lib/constants.js'
import { formatRupees } from '../lib/format.js'

const TABS = [
  { id: 'restaurants', label: 'Restaurants' },
  { id: 'dishes', label: 'Dishes' },
]

const DIET_STRICTNESS = {
  jain: 0,
  veg: 1,
  eggetarian: 2,
  nonveg: 3,
}

const EMPTY_RESULTS = {
  restaurants: [],
  restaurantsTotal: 0,
  restaurantsPage: 1,
  restaurantsPages: 0,
  dishes: [],
  dishesTotal: 0,
  dishesPage: 1,
  dishesPages: 0,
}

export function BrowsePage() {
  const { navigate } = useRouter()
  const { user } = useAuth()
  const cart = useCart()
  const [tab, setTab] = useState('restaurants')
  const [query, setQuery] = useState('')
  const [city, setCity] = useState('')
  const [cuisine, setCuisine] = useState('')
  const [diet, setDiet] = useState('')
  const [maxPrice, setMaxPrice] = useState('')
  const [openOnly, setOpenOnly] = useState(false)

  const [results, setResults] = useState(EMPTY_RESULTS)
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [error, setError] = useState(null)
  const [addingId, setAddingId] = useState(null)
  const [addedId, setAddedId] = useState(null)

  const requestId = useRef(0)

  const profileDiet = user?.diet || ''
  const profileAllergens = user?.allergens || []
  const dietClamped =
    Boolean(profileDiet && diet) &&
    (DIET_STRICTNESS[diet] ?? 99) > (DIET_STRICTNESS[profileDiet] ?? 99)

  const buildParams = (page = 1) => ({
    q: query.trim() || undefined,
    city: city || undefined,
    cuisine: cuisine || undefined,
    diet: diet || undefined,
    max_price: maxPrice === '' ? undefined : Number(maxPrice),
    is_open: openOnly ? true : undefined,
    page,
    page_size: 20,
  })

  useEffect(() => {
    const current = (requestId.current += 1)
    setLoading(true)
    setLoadingMore(false)
    setError(null)
    const timer = setTimeout(async () => {
      const params = {
        q: query.trim() || undefined,
        city: city || undefined,
        cuisine: cuisine || undefined,
        diet: diet || undefined,
        max_price: maxPrice === '' ? undefined : Number(maxPrice),
        is_open: openOnly ? true : undefined,
        page: 1,
        page_size: 20,
      }
      try {
        const [restaurants, dishes] = await Promise.all([
          listRestaurants(params),
          searchDishes(params),
        ])
        if (requestId.current !== current) return
        setResults({
          restaurants: restaurants.items || [],
          restaurantsTotal: restaurants.total ?? (restaurants.items || []).length,
          restaurantsPage: restaurants.page ?? 1,
          restaurantsPages: restaurants.pages ?? 0,
          dishes: dishes.items || [],
          dishesTotal: dishes.total ?? (dishes.items || []).length,
          dishesPage: dishes.page ?? 1,
          dishesPages: dishes.pages ?? 0,
        })
      } catch (err) {
        if (requestId.current === current) setError(err.message)
      } finally {
        if (requestId.current === current) setLoading(false)
      }
    }, 300)
    return () => clearTimeout(timer)
  }, [query, city, cuisine, diet, maxPrice, openOnly])

  const loadMore = async () => {
    const current = requestId.current
    setLoadingMore(true)
    setError(null)
    try {
      if (tab === 'restaurants') {
        const nextPage = results.restaurantsPage + 1
        const data = await listRestaurants(buildParams(nextPage))
        if (requestId.current !== current) return
        setResults((prev) => ({
          ...prev,
          restaurants: [...prev.restaurants, ...(data.items || [])],
          restaurantsTotal: data.total ?? prev.restaurantsTotal,
          restaurantsPage: data.page ?? nextPage,
          restaurantsPages: data.pages ?? prev.restaurantsPages,
        }))
      } else {
        const nextPage = results.dishesPage + 1
        const data = await searchDishes(buildParams(nextPage))
        if (requestId.current !== current) return
        setResults((prev) => ({
          ...prev,
          dishes: [...prev.dishes, ...(data.items || [])],
          dishesTotal: data.total ?? prev.dishesTotal,
          dishesPage: data.page ?? nextPage,
          dishesPages: data.pages ?? prev.dishesPages,
        }))
      }
    } catch (err) {
      if (requestId.current === current) setError(err.message)
    } finally {
      if (requestId.current === current) setLoadingMore(false)
    }
  }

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

  const hasFilters = Boolean(query || city || cuisine || diet || maxPrice || openOnly)
  const resetFilters = () => {
    setQuery('')
    setCity('')
    setCuisine('')
    setDiet('')
    setMaxPrice('')
    setOpenOnly(false)
  }

  const activeCount = results.restaurantsTotal + results.dishesTotal
  const hasMoreRestaurants = results.restaurantsPage < results.restaurantsPages
  const hasMoreDishes = results.dishesPage < results.dishesPages

  return (
    <AppLayout>
      <div className="space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Browse the menu</h1>
            <p className="mt-1 text-sm text-slate-500">
              Search real restaurants and dishes, then add straight to your cart.
            </p>
          </div>
          <Button variant="secondary" onClick={() => navigate('/dashboard')}>
            Ask the Genie instead
          </Button>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
          <FormField label="Search" htmlFor="browse-search">
            <TextInput
              id="browse-search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search restaurants or dishes…"
            />
          </FormField>
          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <FormField label="City" htmlFor="browse-city">
              <Select id="browse-city" value={city} onChange={(event) => setCity(event.target.value)}>
                <option value="">Any city</option>
                {CITIES.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField label="Cuisine" htmlFor="browse-cuisine">
              <Select
                id="browse-cuisine"
                value={cuisine}
                onChange={(event) => setCuisine(event.target.value)}
              >
                <option value="">Any cuisine</option>
                {CUISINES.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField label="Diet" htmlFor="browse-diet">
              <Select id="browse-diet" value={diet} onChange={(event) => setDiet(event.target.value)}>
                <option value="">
                  {profileDiet ? `Profile default (${DIET_LABELS[profileDiet] || profileDiet})` : 'Any diet'}
                </option>
                {DIETS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField label="Max price (₹)" htmlFor="browse-price">
              <TextInput
                id="browse-price"
                type="number"
                min="0"
                value={maxPrice}
                onChange={(event) => setMaxPrice(event.target.value)}
                placeholder="e.g. 300"
              />
            </FormField>
          </div>
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-600">
              <input
                type="checkbox"
                checked={openOnly}
                onChange={(event) => setOpenOnly(event.target.checked)}
                className="h-4 w-4 rounded border-slate-300 text-orange-500 focus:ring-orange-400"
              />
              Open now only
            </label>
            {hasFilters && (
              <button
                type="button"
                onClick={resetFilters}
                className="text-xs font-medium text-orange-600 hover:underline"
              >
                Reset filters
              </button>
            )}
          </div>
        </div>

        {(dietClamped || profileAllergens.length > 0) && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
            <span>
              {dietClamped && (
                <>
                  Showing <strong>{DIET_LABELS[profileDiet] || profileDiet}</strong> results to match
                  your saved diet preference (safety guardrails prevent loosening it here).{' '}
                </>
              )}
              {profileAllergens.length > 0 && (
                <>
                  Excluding your allergens: <strong>{profileAllergens.join(', ')}</strong>.
                </>
              )}
            </span>
            <button
              type="button"
              onClick={() => navigate('/profile')}
              className="shrink-0 font-semibold text-amber-900 underline"
            >
              Edit in Profile
            </button>
          </div>
        )}

        {error && <ErrorAlert>{error}</ErrorAlert>}

        <div className="flex items-center gap-2">
          {TABS.map((option) => {
            const count =
              option.id === 'restaurants' ? results.restaurantsTotal : results.dishesTotal
            return (
              <button
                key={option.id}
                type="button"
                onClick={() => setTab(option.id)}
                className={`rounded-xl px-4 py-2 text-sm font-semibold transition ${
                  tab === option.id
                    ? 'bg-orange-500 text-white'
                    : 'bg-white text-slate-600 ring-1 ring-inset ring-slate-200 hover:bg-slate-50'
                }`}
              >
                {option.label}
                <span className="ml-1.5 opacity-70">{count}</span>
              </button>
            )
          })}
        </div>

        {loading ? (
          <p className="text-sm text-slate-400">Finding options…</p>
        ) : tab === 'restaurants' ? (
          results.restaurants.length === 0 ? (
            <EmptyState
              emoji="🍽️"
              title="No restaurants match"
              description="Try loosening your filters or searching a different city."
              action={hasFilters ? <Button variant="secondary" onClick={resetFilters}>Reset filters</Button> : null}
            />
          ) : (
            <div className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {results.restaurants.map((restaurant) => (
                  <RestaurantCard
                    key={restaurant.id}
                    restaurant={restaurant}
                    onOpen={(id) => navigate(`/restaurants/${id}`)}
                  />
                ))}
              </div>
              {hasMoreRestaurants && (
                <div className="flex justify-center">
                  <Button variant="secondary" onClick={loadMore} loading={loadingMore}>
                    Load more restaurants ({results.restaurants.length} of {results.restaurantsTotal})
                  </Button>
                </div>
              )}
            </div>
          )
        ) : results.dishes.length === 0 ? (
          <EmptyState
            emoji="🍜"
            title="No dishes match"
            description="Try a different keyword or widen your filters."
            action={hasFilters ? <Button variant="secondary" onClick={resetFilters}>Reset filters</Button> : null}
          />
        ) : (
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {results.dishes.map((dish) => (
                <DishCard
                  key={dish.id}
                  dish={dish}
                  showRestaurant
                  onAdd={addDish}
                  adding={addingId === dish.id}
                />
              ))}
            </div>
            {hasMoreDishes && (
              <div className="flex justify-center">
                <Button variant="secondary" onClick={loadMore} loading={loadingMore}>
                  Load more dishes ({results.dishes.length} of {results.dishesTotal})
                </Button>
              </div>
            )}
          </div>
        )}

        {!loading && activeCount > 0 && (
          <p className="text-center text-xs text-slate-400">
            Prices shown per dish. Cart total updates as you add items.
          </p>
        )}

        {cart.cart && (cart.cart.item_count ?? 0) > 0 && (
          <div className="sticky bottom-4 flex items-center justify-between gap-3 rounded-2xl border border-orange-200 bg-white px-4 py-3 shadow-lg">
            <div className="text-sm">
              <p className="font-semibold text-slate-900">
                {cart.cart.item_count} item{cart.cart.item_count === 1 ? '' : 's'} in cart
              </p>
              <p className="text-xs text-slate-500">{formatRupees(cart.cart.total_amount)}</p>
            </div>
            <Button onClick={() => navigate('/dashboard')}>Review with Genie</Button>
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
