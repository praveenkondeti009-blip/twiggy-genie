import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  addCartItem,
  clearCart as clearCartRequest,
  getCart,
  removeCartItem,
  updateCartItem,
} from '../api/endpoints.js'
import { CartContext } from './cartStore.js'
import { useAuth } from './authStore.js'

export function CartProvider({ children }) {
  const { isAuthenticated } = useAuth()
  const [cart, setCart] = useState(null)
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const load = useCallback(async () => {
    if (!isAuthenticated) return null
    setLoading(true)
    setError(null)
    try {
      const data = await getCart()
      setCart(data)
      return data
    } catch (err) {
      setError(err.message)
      return null
    } finally {
      setLoading(false)
    }
  }, [isAuthenticated])

  useEffect(() => {
    if (isAuthenticated) {
      load()
    } else {
      setCart(null)
      setError(null)
    }
  }, [isAuthenticated, load])

  const run = useCallback(async (fn) => {
    setBusy(true)
    setError(null)
    try {
      const data = await fn()
      if (data) setCart(data)
      return data
    } catch (err) {
      setError(err.message)
      throw err
    } finally {
      setBusy(false)
    }
  }, [])

  const add = useCallback(
    (dishId, quantity = 1) => run(() => addCartItem(dishId, quantity)),
    [run],
  )

  const updateQuantity = useCallback(
    (dishId, quantity) => run(() => updateCartItem(dishId, { quantity })),
    [run],
  )

  const remove = useCallback((dishId) => run(() => removeCartItem(dishId)), [run])

  const clear = useCallback(() => run(() => clearCartRequest()), [run])

  const value = useMemo(
    () => ({
      cart,
      loading,
      busy,
      error,
      load,
      add,
      updateQuantity,
      remove,
      clear,
      setCart,
    }),
    [cart, loading, busy, error, load, add, updateQuantity, remove, clear],
  )

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>
}
