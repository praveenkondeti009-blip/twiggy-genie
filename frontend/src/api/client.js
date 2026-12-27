// Thin API client for the Twiggy Genie backend.
// The base URL is configured via VITE_API_BASE_URL (see .env.example).

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
).replace(/\/$/, '')

// --- token store -----------------------------------------------------------

const TOKEN_KEY = 'twiggy_token'

export function getToken() {
  try {
    return window.localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setToken(token) {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_KEY, token)
    } else {
      window.localStorage.removeItem(TOKEN_KEY)
    }
  } catch {
    // Storage can be unavailable (private mode); ignore.
  }
}

export function clearToken() {
  setToken(null)
}

// --- error type ------------------------------------------------------------

export class ApiError extends Error {
  constructor(message, { status = 0, code = null, detail = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.detail = detail
  }
}

async function toApiError(response) {
  let body = null
  try {
    body = await response.json()
  } catch {
    body = null
  }
  const detail = body?.detail
  let message
  if (typeof detail === 'string' && detail) {
    message = detail
  } else if (Array.isArray(detail)) {
    message = detail
      .map((item) => item?.msg || JSON.stringify(item))
      .join(', ')
  } else if (body?.message) {
    message = body.message
  } else {
    message = `Request failed with status ${response.status}`
  }
  return new ApiError(message, {
    status: response.status,
    code: body?.code || null,
    detail: detail ?? null,
  })
}

// --- 401 handling ----------------------------------------------------------

let unauthorizedHandler = null

/** Register a callback fired whenever any request returns 401. */
export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler
}

/** Clear the token and notify the app (used on any 401). */
export function reportUnauthorized() {
  clearToken()
  if (unauthorizedHandler) {
    unauthorizedHandler()
  }
}

// --- core request ----------------------------------------------------------

/**
 * Perform an authenticated JSON request.
 *
 * @param {string} path  Path relative to API_BASE_URL (e.g. "/api/auth/me").
 * @param {object} [options]
 * @param {string} [options.method]
 * @param {object} [options.body]    Plain object, serialised as JSON.
 * @param {object} [options.headers]
 */
export async function request(path, options = {}) {
  const { method = 'GET', body, headers = {}, ...rest } = options
  const finalHeaders = { Accept: 'application/json', ...headers }

  let payload
  if (body !== undefined) {
    finalHeaders['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }

  const token = getToken()
  if (token) {
    finalHeaders.Authorization = `Bearer ${token}`
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method,
    headers: finalHeaders,
    body: payload,
    ...rest,
  })

  if (!response.ok) {
    const error = await toApiError(response)
    if (response.status === 401) {
      reportUnauthorized()
    }
    throw error
  }

  if (response.status === 204) {
    return null
  }
  const text = await response.text()
  return text ? JSON.parse(text) : null
}

/** Fetch service health from GET /api/health. */
export function fetchHealth() {
  return request('/api/health')
}

export { API_BASE_URL }
