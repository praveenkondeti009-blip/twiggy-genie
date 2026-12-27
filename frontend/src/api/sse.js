// Server-Sent Events consumer for the streaming chat endpoints.
//
// The three streaming endpoints are HTTP POSTs returning `text/event-stream`.
// EventSource cannot issue POSTs, so we consume them with fetch + a ReadableStream
// reader and parse the SSE frames by hand (buffering partial lines across chunks).
import { API_BASE_URL, getToken, reportUnauthorized } from './client.js'

function parseErrorBody(text) {
  if (!text) return {}
  try {
    const body = JSON.parse(text)
    const detail = body?.detail
    return {
      message:
        typeof detail === 'string' ? detail : body?.message || 'The request failed.',
      code: body?.code || null,
    }
  } catch {
    return { message: text.slice(0, 300) }
  }
}

/**
 * Stream an SSE endpoint, invoking `onEvent(eventName, payload)` for each frame.
 *
 * @param {string} path  e.g. "/api/chat/conversations/123/messages"
 * @param {object} body  JSON request body.
 * @param {object} options
 * @param {AbortSignal} [options.signal]  AbortController signal for the Stop button.
 * @param {(event: string, data: object) => void} options.onEvent
 */
export async function streamSSE(path, body, { signal, onEvent } = {}) {
  const headers = {
    Accept: 'text/event-stream',
    'Content-Type': 'application/json',
  }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch(`${API_BASE_URL}${path}`, {
    method: 'POST',
    headers,
    body: JSON.stringify(body ?? {}),
    signal,
  })

  if (response.status === 401) {
    reportUnauthorized()
    throw new Error('Your session expired. Please sign in again.')
  }

  if (!response.ok) {
    const text = await response.text().catch(() => '')
    const { message } = parseErrorBody(text)
    throw new Error(message)
  }

  if (!response.body) {
    throw new Error('Streaming is not supported in this browser.')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let eventName = 'message'
  let dataLines = []

  const dispatch = () => {
    if (dataLines.length === 0) {
      eventName = 'message'
      return
    }
    const raw = dataLines.join('\n')
    let payload
    try {
      payload = raw ? JSON.parse(raw) : null
    } catch {
      payload = { raw }
    }
    try {
      onEvent(eventName, payload)
    } catch {
      // A rendering error must never break the stream.
    }
    eventName = 'message'
    dataLines = []
  }

  const handleLine = (rawLine) => {
    const line = rawLine.endsWith('\r') ? rawLine.slice(0, -1) : rawLine
    if (line === '') {
      dispatch()
    } else if (line.startsWith('event:')) {
      eventName = line.slice(6).trim()
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).replace(/^ /, ''))
    }
    // Comments (":...") and other fields (id:, retry:) are ignored.
  }

  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let newlineIndex = buffer.indexOf('\n')
      while (newlineIndex !== -1) {
        handleLine(buffer.slice(0, newlineIndex))
        buffer = buffer.slice(newlineIndex + 1)
        newlineIndex = buffer.indexOf('\n')
      }
    }
    if (buffer.length > 0) {
      handleLine(buffer)
      buffer = ''
    }
    dispatch()
  } finally {
    reader.releaseLock?.()
  }
}
