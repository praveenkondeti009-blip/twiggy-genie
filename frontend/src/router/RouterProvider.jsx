import { useCallback, useEffect, useMemo, useState } from 'react'
import { RouterContext, readHashPath } from './routerStore.js'

export function RouterProvider({ children }) {
  const [path, setPath] = useState(readHashPath)

  useEffect(() => {
    const onChange = () => setPath(readHashPath())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])

  const navigate = useCallback((to, { replace = false } = {}) => {
    const target = to && to.startsWith('/') ? to : `/${to || ''}`
    const nextHash = `#${target}`
    if (window.location.hash === nextHash) {
      setPath(readHashPath())
      return
    }
    if (replace) {
      window.location.replace(nextHash)
    } else {
      window.location.hash = target
    }
    setPath(target)
    window.scrollTo?.(0, 0)
  }, [])

  const value = useMemo(() => ({ path, navigate }), [path, navigate])

  return <RouterContext.Provider value={value}>{children}</RouterContext.Provider>
}
