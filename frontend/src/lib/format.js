// Small formatting helpers.

export function formatRupees(amount) {
  const value = Number(amount)
  if (!Number.isFinite(value)) return '₹0'
  return `₹${value.toLocaleString('en-IN')}`
}

function parseDate(value) {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

export function formatDateTime(value) {
  const date = parseDate(value)
  if (!date) return '—'
  return date.toLocaleString('en-IN', {
    day: '2-digit',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatTime(value) {
  const date = parseDate(value)
  if (!date) return '—'
  return date.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })
}

export function formatDate(value) {
  const date = parseDate(value)
  if (!date) return '—'
  return date.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })
}

export function secondsUntil(value) {
  const date = parseDate(value)
  if (!date) return null
  return Math.round((date.getTime() - Date.now()) / 1000)
}

export function formatEta(minutes) {
  const n = Number(minutes)
  if (!Number.isFinite(n) || n <= 0) return ''
  if (n < 120) return `${Math.round(n)} min`
  const hours = Math.floor(n / 60)
  const mins = Math.round(n % 60)
  return mins ? `${hours}h ${mins}m` : `${hours}h`
}

export function titleCase(value) {
  if (!value) return ''
  return value
    .toString()
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (char) => char.toUpperCase())
}
