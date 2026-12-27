import { DishCard } from './DishCard.jsx'
import { RestaurantCard } from './RestaurantCard.jsx'

export function ToolResultCards({ toolName, payload, onOpenRestaurant, onAddDish, addingId }) {
  if (!payload || typeof payload !== 'object') return null

  if (toolName === 'search_restaurants') {
    const results = Array.isArray(payload.results) ? payload.results : []
    if (results.length === 0) return null
    return (
      <div className="mt-2 grid gap-3 sm:grid-cols-2">
        {results.map((restaurant) => (
          <RestaurantCard key={restaurant.id} restaurant={restaurant} onOpen={onOpenRestaurant} />
        ))}
      </div>
    )
  }

  if (toolName === 'get_menu') {
    const items = Array.isArray(payload.items) ? payload.items : []
    if (items.length === 0) return null
    return (
      <div className="mt-2 grid gap-3 sm:grid-cols-2">
        {items.map((dish) => (
          <DishCard
            key={dish.id}
            dish={dish}
            onAdd={onAddDish}
            adding={addingId === dish.id}
          />
        ))}
      </div>
    )
  }

  return null
}
