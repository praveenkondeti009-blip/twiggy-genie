import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  clearToken,
  getToken,
  setToken,
  setUnauthorizedHandler,
} from '../api/client.js'
import { getMe, login as loginRequest, signup as signupRequest, updateMe } from '../api/endpoints.js'
import { AuthContext } from './authStore.js'
import { useRouter } from '../router/routerStore.js'

export function AuthProvider({ children }) {
  const { navigate } = useRouter()
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const redirectToLogin = useCallback(() => {
    setUser(null)
    navigate('/login')
  }, [navigate])

  useEffect(() => {
    setUnauthorizedHandler(redirectToLogin)
  }, [redirectToLogin])

  // Bootstrap: restore the session from the stored token.
  useEffect(() => {
    let active = true
    if (!getToken()) {
      setLoading(false)
      return undefined
    }
    ;(async () => {
      try {
        const me = await getMe()
        if (active) setUser(me)
      } catch {
        // 401 already clears the token and redirects.
      } finally {
        if (active) setLoading(false)
      }
    })()
    return () => {
      active = false
    }
  }, [])

  const login = useCallback(async (email, password) => {
    const data = await loginRequest({ email, password })
    setToken(data.access_token)
    const me = await getMe()
    setUser(me)
    return me
  }, [])

  const signup = useCallback(async (payload) => {
    const data = await signupRequest(payload)
    setToken(data.token.access_token)
    setUser(data.user)
    return data.user
  }, [])

  const logout = useCallback(() => {
    clearToken()
    setUser(null)
    navigate('/')
  }, [navigate])

  const updateProfile = useCallback(async (patch) => {
    const updated = await updateMe(patch)
    setUser(updated)
    return updated
  }, [])

  const refreshUser = useCallback(async () => {
    const me = await getMe()
    setUser(me)
    return me
  }, [])

  const value = useMemo(
    () => ({
      user,
      loading,
      isAuthenticated: Boolean(user),
      login,
      signup,
      logout,
      updateProfile,
      refreshUser,
    }),
    [user, loading, login, signup, logout, updateProfile, refreshUser],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
