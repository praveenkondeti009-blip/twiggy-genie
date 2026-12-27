// Tiny hash-based router store (no external dependency).
import { createContext, useContext } from 'react'

export const RouterContext = createContext({
  path: '/',
  navigate: () => {},
})

export function useRouter() {
  return useContext(RouterContext)
}

/** Read the current path from the URL hash (e.g. "#/orders/3" -> "/orders/3"). */
export function readHashPath() {
  const hash = window.location.hash || ''
  const raw = hash.startsWith('#') ? hash.slice(1) : hash
  if (!raw) return '/'
  return raw.startsWith('/') ? raw : `/${raw}`
}

/**
 * Match a path against a pattern such as "/orders/:id".
 * Returns a params object on a match, or null otherwise.
 */
export function matchPattern(path, pattern) {
  const pathParts = path.split('/').filter(Boolean)
  const patternParts = pattern.split('/').filter(Boolean)
  if (pathParts.length !== patternParts.length) return null
  const params = {}
  for (let i = 0; i < patternParts.length; i += 1) {
    const part = patternParts[i]
    if (part.startsWith(':')) {
      params[part.slice(1)] = decodeURIComponent(pathParts[i])
    } else if (part !== pathParts[i]) {
      return null
    }
  }
  return params
}
