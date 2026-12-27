// Typed-ish helpers for every Twiggy Genie REST endpoint.
import { request } from './client.js'

function buildQuery(params = {}) {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) {
      for (const item of value) {
        if (item === undefined || item === null || item === '') continue
        search.append(key, String(item))
      }
    } else {
      search.append(key, String(value))
    }
  }
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

// --- auth ------------------------------------------------------------------

export const signup = (payload) =>
  request('/api/auth/signup', { method: 'POST', body: payload })

export const login = (payload) =>
  request('/api/auth/login', { method: 'POST', body: payload })

export const getMe = () => request('/api/auth/me')

export const updateMe = (payload) =>
  request('/api/auth/me', { method: 'PATCH', body: payload })

// --- catalog ---------------------------------------------------------------

export const listRestaurants = (params = {}) =>
  request(`/api/restaurants${buildQuery(params)}`)

export const getRestaurant = (id) =>
  request(`/api/restaurants/${encodeURIComponent(id)}`)

export const getMenu = (id, params = {}) =>
  request(`/api/restaurants/${encodeURIComponent(id)}/menu${buildQuery(params)}`)

export const searchDishes = (params = {}) =>
  request(`/api/dishes${buildQuery(params)}`)

// --- cart ------------------------------------------------------------------

export const getCart = () => request('/api/cart')

export const addCartItem = (dishId, quantity = 1) =>
  request('/api/cart/items', { method: 'POST', body: { dish_id: dishId, quantity } })

export const updateCartItem = (dishId, patch) =>
  request(`/api/cart/items/${encodeURIComponent(dishId)}`, {
    method: 'PATCH',
    body: patch,
  })

export const removeCartItem = (dishId) =>
  request(`/api/cart/items/${encodeURIComponent(dishId)}`, { method: 'DELETE' })

export const clearCart = () => request('/api/cart', { method: 'DELETE' })

// --- orders ----------------------------------------------------------------

export const previewOrder = (payload = {}) =>
  request('/api/orders/preview', { method: 'POST', body: payload })

export const approveHighValue = (confirmationId) =>
  request('/api/orders/approve-high-value', {
    method: 'POST',
    body: { confirmation_id: confirmationId },
  })

export const placeOrder = (confirmationId) =>
  request('/api/orders/place', {
    method: 'POST',
    body: { confirmation_id: confirmationId },
  })

export const listOrders = (params = {}) =>
  request(`/api/orders${buildQuery(params)}`)

export const getOrder = (id) => request(`/api/orders/${encodeURIComponent(id)}`)

export const cancelOrder = (id) =>
  request(`/api/orders/${encodeURIComponent(id)}/cancel`, { method: 'POST' })

// --- chat ------------------------------------------------------------------

export const createConversation = (title) =>
  request('/api/chat/conversations', { method: 'POST', body: { title } })

export const listConversations = () => request('/api/chat/conversations')

export const getConversation = (id) =>
  request(`/api/chat/conversations/${encodeURIComponent(id)}`)

export const deleteConversation = (id) =>
  request(`/api/chat/conversations/${encodeURIComponent(id)}`, { method: 'DELETE' })

export const clearConversation = (id) =>
  request(`/api/chat/conversations/${encodeURIComponent(id)}/clear`, { method: 'POST' })

// --- memory ----------------------------------------------------------------

export const getMemory = () => request('/api/chat/memory')

export const clearMemory = () => request('/api/chat/memory', { method: 'DELETE' })
