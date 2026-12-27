// Shared domain constants mirroring the backend dataset / contract.

export const APP_NAME = 'Twiggy Genie'
export const TAGLINE = 'Your AI-powered food ordering assistant.'

export const CITIES = ['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune']

export const DIETS = [
  { value: 'veg', label: 'Vegetarian' },
  { value: 'nonveg', label: 'Non-vegetarian' },
  { value: 'jain', label: 'Jain' },
  { value: 'eggetarian', label: 'Eggetarian' },
]

export const DIET_LABELS = {
  veg: 'Veg',
  nonveg: 'Non-veg',
  jain: 'Jain',
  eggetarian: 'Eggetarian',
}

export const ALLERGENS = [
  'dairy',
  'egg',
  'gluten',
  'peanut',
  'shellfish',
  'soy',
  'tree_nut',
]

export const CUISINES = [
  'North Indian',
  'South Indian',
  'Chinese',
  'Biryani',
  'Street Food',
  'Healthy',
  'Desserts',
  'Seafood',
]

// Cuisine -> emoji + gradient, used as an image-free placeholder.
export const CUISINE_STYLES = {
  'North Indian': { emoji: '🍛', gradient: 'from-orange-400 to-amber-500' },
  'South Indian': { emoji: '🥘', gradient: 'from-amber-400 to-orange-500' },
  Chinese: { emoji: '🍜', gradient: 'from-rose-400 to-orange-400' },
  Biryani: { emoji: '🍚', gradient: 'from-orange-500 to-red-400' },
  'Street Food': { emoji: '🥟', gradient: 'from-amber-500 to-orange-600' },
  Healthy: { emoji: '🥗', gradient: 'from-lime-400 to-emerald-500' },
  Desserts: { emoji: '🍮', gradient: 'from-pink-400 to-orange-400' },
  Seafood: { emoji: '🦐', gradient: 'from-sky-400 to-teal-500' },
}

export const DEFAULT_CUISINE_STYLE = { emoji: '🍽️', gradient: 'from-orange-400 to-amber-500' }

export const ORDER_FLOW = ['placed', 'accepted', 'preparing', 'out_for_delivery', 'delivered']

export const STATUS_LABELS = {
  placed: 'Placed',
  accepted: 'Accepted',
  preparing: 'Preparing',
  out_for_delivery: 'Out for delivery',
  delivered: 'Delivered',
  cancelled: 'Cancelled',
}

export const STATUS_TIMESTAMP_FIELD = {
  placed: 'placed_at',
  accepted: 'accepted_at',
  preparing: 'preparing_at',
  out_for_delivery: 'out_for_delivery_at',
  delivered: 'delivered_at',
  cancelled: 'cancelled_at',
}

export const SUGGESTIONS = [
  'Find a cheap veg lunch under ₹200 in Mumbai',
  'Order a spicy biryani for two',
  'Add a jain-friendly thali to my cart',
  'What can I get for dinner under ₹300 in Delhi?',
  'Something healthy and high-protein in Bengaluru',
  'Show me the best-rated South Indian places near me',
]

export const HERO_CHIPS = [
  'Cheap veg lunch under ₹200 in Mumbai',
  'Spicy biryani for two',
  'Jain-friendly thali',
  'Dessert under ₹150 in Pune',
]
