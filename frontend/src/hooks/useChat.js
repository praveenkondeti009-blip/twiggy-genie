import { useCallback, useEffect, useRef, useState } from 'react'
import { streamSSE } from '../api/sse.js'
import {
  createConversation,
  deleteConversation as deleteConversationRequest,
  getConversation,
  listConversations,
} from '../api/endpoints.js'

let liveCounter = 0

function deriveToolEvents(messages) {
  return (messages || [])
    .filter((message) => message.role === 'tool')
    .map((message) => {
      const meta = message.data || {}
      const ok = meta.ok !== false
      const blocked = meta.error_code === 'requires_confirmation'
      return {
        id: `hist-${message.id}`,
        tool: message.tool_name || meta.tool || 'tool',
        args: meta.args ?? null,
        status: ok ? 'ok' : blocked ? 'blocked' : 'error',
        duration_ms: meta.duration_ms ?? null,
        error_code: meta.error_code ?? null,
      }
    })
}

/**
 * Manages conversations, the live transcript, SSE streaming and the pending
 * order confirmation for the Genie chat dashboard.
 */
export function useChat({ onCartUpdated, onOrderPlaced, onOrderStatus } = {}) {
  const [conversations, setConversations] = useState([])
  const [activeId, setActiveId] = useState(null)
  const [messages, setMessages] = useState([])
  const [pending, setPending] = useState(null)
  const [preview, setPreview] = useState(null)
  const [toolEvents, setToolEvents] = useState([])
  const [streaming, setStreaming] = useState(false)
  const [error, setError] = useState(null)
  const [loadingConversation, setLoadingConversation] = useState(false)
  const [lastOrder, setLastOrder] = useState(null)

  const abortRef = useRef(null)
  const activeIdRef = useRef(null)
  const streamingRef = useRef(false)
  const handlersRef = useRef({})

  useEffect(() => {
    handlersRef.current = { onCartUpdated, onOrderPlaced, onOrderStatus }
  }, [onCartUpdated, onOrderPlaced, onOrderStatus])

  useEffect(() => {
    activeIdRef.current = activeId
  }, [activeId])

  useEffect(() => {
    streamingRef.current = streaming
  }, [streaming])

  const loadConversations = useCallback(async () => {
    try {
      const list = await listConversations()
      setConversations(list)
      return list
    } catch (err) {
      setError(err.message)
      return []
    }
  }, [])

  const applyDetail = useCallback((detail) => {
    const nextMessages = detail.messages || []
    setMessages(nextMessages)
    setPending(detail.pending || null)
    setPreview(detail.pending?.preview || null)
    setToolEvents(deriveToolEvents(nextMessages))
  }, [])

  const refreshConversation = useCallback(
    async (id) => {
      const detail = await getConversation(id)
      applyDetail(detail)
      return detail
    },
    [applyDetail],
  )

  const openConversation = useCallback(
    async (id) => {
      setActiveId(id)
      activeIdRef.current = id
      setLoadingConversation(true)
      setError(null)
      try {
        await refreshConversation(id)
      } catch (err) {
        setError(err.message)
      } finally {
        setLoadingConversation(false)
      }
    },
    [refreshConversation],
  )

  const startNewConversation = useCallback(async () => {
    setError(null)
    try {
      const conversation = await createConversation()
      setConversations((prev) => [conversation, ...prev.filter((c) => c.id !== conversation.id)])
      setActiveId(conversation.id)
      activeIdRef.current = conversation.id
      setMessages([])
      setPending(null)
      setPreview(null)
      setToolEvents([])
      return conversation
    } catch (err) {
      setError(err.message)
      return null
    }
  }, [])

  const removeConversation = useCallback(
    async (id) => {
      try {
        await deleteConversationRequest(id)
      } catch (err) {
        setError(err.message)
        return
      }
      setConversations((prev) => prev.filter((conversation) => conversation.id !== id))
      if (activeIdRef.current === id) {
        setActiveId(null)
        activeIdRef.current = null
        setMessages([])
        setPending(null)
        setPreview(null)
        setToolEvents([])
      }
    },
    [],
  )

  const handleEvent = useCallback(
    (assistantId) => (eventName, data) => {
      const patchAssistant = (updater) =>
        setMessages((prev) =>
          prev.map((message) => (message.id === assistantId ? updater(message) : message)),
        )

      switch (eventName) {
        case 'message_started':
          break
        case 'text_delta':
          patchAssistant((message) => ({ ...message, content: message.content + (data.delta || '') }))
          break
        case 'tool_started': {
          liveCounter += 1
          setToolEvents((prev) => [
            ...prev,
            {
              id: `live-${liveCounter}`,
              tool: data.tool,
              args: data.args ?? null,
              status: 'running',
              duration_ms: null,
              error_code: null,
            },
          ])
          break
        }
        case 'tool_completed': {
          const status = data.blocked ? 'blocked' : data.ok ? 'ok' : 'error'
          setToolEvents((prev) => {
            const reverseIndex = [...prev]
              .reverse()
              .findIndex((item) => item.tool === data.tool && item.status === 'running')
            if (reverseIndex === -1) {
              liveCounter += 1
              return [
                ...prev,
                {
                  id: `live-${liveCounter}`,
                  tool: data.tool,
                  args: null,
                  status,
                  duration_ms: data.duration_ms ?? null,
                  error_code: data.error_code ?? null,
                },
              ]
            }
            const index = prev.length - 1 - reverseIndex
            return prev.map((item, i) =>
              i === index
                ? {
                    ...item,
                    status,
                    duration_ms: data.duration_ms ?? null,
                    error_code: data.error_code ?? null,
                  }
                : item,
            )
          })
          break
        }
        case 'cart_updated':
          handlersRef.current.onCartUpdated?.(data.cart)
          break
        case 'order_preview':
          setPreview(data.preview || null)
          break
        case 'confirmation_required':
          setPending({
            id: data.pending_id,
            confirmation_id: data.confirmation_id,
            requires_extra_approval: data.requires_extra_approval,
            extra_approved: false,
            total_amount: data.total_amount,
            expires_at: data.expires_at ?? null,
            message: data.message ?? null,
          })
          break
        case 'order_placed':
          setPending(null)
          setPreview(null)
          setLastOrder(data.order || null)
          handlersRef.current.onOrderPlaced?.(data.order)
          break
        case 'order_status':
          handlersRef.current.onOrderStatus?.(data.tracking)
          break
        case 'error':
          setError(data.message || 'Something went wrong.')
          setMessages((prev) => [
            ...prev,
            {
              id: `err-${liveCounter}-${prev.length}`,
              role: 'system',
              content: data.message || 'Something went wrong.',
              created_at: new Date().toISOString(),
              isError: true,
              retryable: data.retryable,
            },
          ])
          break
        case 'message_completed':
        default:
          break
      }
    },
    [],
  )

  const runStream = useCallback(
    async (path, body, assistantId) => {
      const controller = new AbortController()
      abortRef.current = controller
      setStreaming(true)
      let aborted = false
      try {
        await streamSSE(path, body, {
          signal: controller.signal,
          onEvent: handleEvent(assistantId),
        })
      } catch (err) {
        if (err.name === 'AbortError') {
          aborted = true
        } else {
          setError(err.message)
        }
      } finally {
        setStreaming(false)
        abortRef.current = null
        if (assistantId) {
          setMessages((prev) =>
            prev.map((message) =>
              message.id === assistantId ? { ...message, streaming: false } : message,
            ),
          )
        }
        if (!aborted && activeIdRef.current) {
          try {
            await refreshConversation(activeIdRef.current)
          } catch {
            // keep the local transcript on refresh failure
          }
        }
      }
    },
    [handleEvent, refreshConversation],
  )

  const sendMessage = useCallback(
    async (rawText) => {
      const text = (rawText || '').trim()
      if (!text || streamingRef.current) return

      setError(null)
      let conversationId = activeIdRef.current
      const assistantId = `local-assistant-${Date.now()}`

      setMessages((prev) => [
        ...prev,
        {
          id: `local-user-${Date.now()}`,
          role: 'user',
          content: text,
          created_at: new Date().toISOString(),
        },
        {
          id: assistantId,
          role: 'assistant',
          content: '',
          streaming: true,
          created_at: new Date().toISOString(),
        },
      ])

      if (!conversationId) {
        const conversation = await startNewConversation()
        if (!conversation) {
          setMessages((prev) => prev.filter((message) => message.id !== assistantId))
          return
        }
        conversationId = conversation.id
      }

      await runStream(
        `/api/chat/conversations/${encodeURIComponent(conversationId)}/messages`,
        { message: text },
        assistantId,
      )
      loadConversations()
    },
    [runStream, startNewConversation, loadConversations],
  )

  const confirmPending = useCallback(
    async (approveHighValue = false) => {
      const conversationId = activeIdRef.current
      const current = pending
      if (!conversationId || !current || streamingRef.current) return
      setError(null)
      await runStream(
        `/api/chat/conversations/${encodeURIComponent(conversationId)}/confirm`,
        { pending_id: current.id, approve_high_value: Boolean(approveHighValue) },
        null,
      )
      loadConversations()
    },
    [pending, runStream, loadConversations],
  )

  const rejectPending = useCallback(async () => {
    const conversationId = activeIdRef.current
    const current = pending
    if (!conversationId || !current || streamingRef.current) return
    setError(null)
    await runStream(
      `/api/chat/conversations/${encodeURIComponent(conversationId)}/reject`,
      { pending_id: current.id },
      null,
    )
    loadConversations()
  }, [pending, runStream, loadConversations])

  const stop = useCallback(() => {
    abortRef.current?.abort()
  }, [])

  const resetConversation = useCallback(() => {
    setActiveId(null)
    activeIdRef.current = null
    setMessages([])
    setPending(null)
    setPreview(null)
    setToolEvents([])
    setError(null)
  }, [])

  useEffect(() => {
    return () => {
      abortRef.current?.abort()
    }
  }, [])

  return {
    conversations,
    activeId,
    messages,
    pending,
    preview,
    toolEvents,
    streaming,
    error,
    loadingConversation,
    lastOrder,
    setError,
    loadConversations,
    openConversation,
    startNewConversation,
    removeConversation,
    sendMessage,
    confirmPending,
    rejectPending,
    stop,
    resetConversation,
  }
}
