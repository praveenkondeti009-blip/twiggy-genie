import { useEffect, useState } from 'react'
import { secondsUntil } from '../lib/format.js'

/** Live countdown (in seconds) to an ISO timestamp; null when no target. */
export function useCountdown(target) {
  const [remaining, setRemaining] = useState(() => secondsUntil(target))

  useEffect(() => {
    setRemaining(secondsUntil(target))
    if (!target) return undefined
    const id = setInterval(() => setRemaining(secondsUntil(target)), 1000)
    return () => clearInterval(id)
  }, [target])

  return remaining
}
