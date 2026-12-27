import { useCallback, useEffect, useRef, useState } from 'react'
import { AppLayout } from '../components/AppLayout.jsx'
import { Badge } from '../components/Badge.jsx'
import { Button } from '../components/Button.jsx'
import { EmptyState } from '../components/EmptyState.jsx'
import { ErrorAlert } from '../components/Form.jsx'
import { Modal } from '../components/Modal.jsx'
import { OrderTimeline } from '../components/OrderTimeline.jsx'
import { StatusBadge } from '../components/StatusBadge.jsx'
import { cancelOrder, getOrder } from '../api/endpoints.js'
import { useRouter } from '../router/routerStore.js'
import { STATUS_LABELS } from '../lib/constants.js'
import { formatDateTime, formatRupees } from '../lib/format.js'

const POLL_MS = 5000
const TERMINAL = ['delivered', 'cancelled']

function MoneyRow({ label, value, strong = false }) {
  return (
    <div className="flex items-center justify-between text-sm">
      <span className={strong ? 'font-semibold text-slate-900' : 'text-slate-500'}>{label}</span>
      <span className={strong ? 'font-bold text-slate-900' : 'text-slate-700'}>
        {formatRupees(value)}
      </span>
    </div>
  )
}

export function OrderTrackingPage({ orderId }) {
  const { navigate } = useRouter()
  const [order, setOrder] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [cancelling, setCancelling] = useState(false)
  const [confirmCancel, setConfirmCancel] = useState(false)
  const terminalRef = useRef(false)

  const applyOrder = useCallback((next) => {
    setOrder(next)
    terminalRef.current = TERMINAL.includes(next?.status)
  }, [])

  const refresh = useCallback(async () => {
    try {
      const data = await getOrder(orderId)
      applyOrder(data)
      return data
    } catch (err) {
      setError(err.message)
      return null
    }
  }, [orderId, applyOrder])

  useEffect(() => {
    let active = true
    terminalRef.current = false
    setLoading(true)
    setError(null)
    ;(async () => {
      try {
        const data = await getOrder(orderId)
        if (active) applyOrder(data)
      } catch (err) {
        if (active) setError(err.message)
      } finally {
        if (active) setLoading(false)
      }
    })()
    return () => {
      active = false
    }
  }, [orderId, applyOrder])

  // Poll while the order is still in flight.
  useEffect(() => {
    const interval = setInterval(() => {
      if (terminalRef.current) return
      refresh()
    }, POLL_MS)
    return () => clearInterval(interval)
  }, [refresh])

  const onCancel = async () => {
    setConfirmCancel(false)
    setCancelling(true)
    setError(null)
    try {
      const data = await cancelOrder(orderId)
      applyOrder(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setCancelling(false)
    }
  }

  const header = (
    <div className="flex items-center justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Order #{orderId}</h1>
        {order && (
          <p className="mt-1 text-sm text-slate-500">
            {order.restaurant_name} · {formatDateTime(order.placed_at)}
          </p>
        )}
      </div>
      <Button variant="secondary" onClick={() => navigate('/orders')}>
        All orders
      </Button>
    </div>
  )

  if (loading) {
    return (
      <AppLayout>
        <div className="mx-auto max-w-3xl space-y-6">
          {header}
          <p className="text-sm text-slate-400">Loading order…</p>
        </div>
      </AppLayout>
    )
  }

  if (!order) {
    return (
      <AppLayout>
        <div className="mx-auto max-w-3xl space-y-6">
          {header}
          {error && <ErrorAlert>{error}</ErrorAlert>}
          <EmptyState
            emoji="🔍"
            title="Order not found"
            description="We couldn't find that order. It may have been removed."
            action={<Button onClick={() => navigate('/orders')}>Back to orders</Button>}
          />
        </div>
      </AppLayout>
    )
  }

  return (
    <AppLayout>
      <div className="mx-auto max-w-3xl space-y-6">
        {header}
        {error && <ErrorAlert>{error}</ErrorAlert>}

        <div className="grid gap-4 md:grid-cols-2">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-semibold text-slate-900">Progress</h2>
              <StatusBadge status={order.status} />
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              {order.eta_minutes != null && <Badge tone="orange">🛵 {order.eta_minutes} min ETA</Badge>}
              {!TERMINAL.includes(order.status) && order.next_status && (
                <Badge tone="amber">Next: {STATUS_LABELS[order.next_status] || order.next_status}</Badge>
              )}
              {!TERMINAL.includes(order.status) && <Badge tone="blue">Live</Badge>}
            </div>

            <div className="mt-5">
              <OrderTimeline order={order} />
            </div>

            {order.cancellable && (
              <Button
                variant="danger"
                className="mt-5"
                loading={cancelling}
                onClick={() => setConfirmCancel(true)}
              >
                Cancel order
              </Button>
            )}
          </section>

          <section className="space-y-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="font-semibold text-slate-900">Items</h2>
              <ul className="mt-3 divide-y divide-slate-100">
                {(order.items || []).map((item) => (
                  <li key={item.dish_id} className="flex items-center justify-between gap-3 py-2">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-800">{item.dish_name}</p>
                      <p className="text-xs text-slate-400">
                        {item.quantity} × {formatRupees(item.unit_price)}
                      </p>
                    </div>
                    <span className="shrink-0 text-sm font-semibold text-slate-800">
                      {formatRupees(item.line_total)}
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="font-semibold text-slate-900">Bill</h2>
              <div className="mt-3 space-y-1">
                <MoneyRow label="Subtotal" value={order.subtotal} />
                <MoneyRow label="Delivery fee" value={order.delivery_fee} />
                <MoneyRow label="Platform fee" value={order.platform_fee} />
                <MoneyRow label="Tax" value={order.tax_amount} />
                <div className="border-t border-slate-100 pt-1">
                  <MoneyRow label="Total" value={order.total_amount} strong />
                </div>
              </div>
              {order.delivery_address && (
                <p className="mt-3 text-xs text-slate-500">Deliver to: {order.delivery_address}</p>
              )}
            </div>
          </section>
        </div>
      </div>

      <Modal
        open={confirmCancel}
        onClose={() => setConfirmCancel(false)}
        title="Cancel this order?"
        description="This can't be undone. Your order will be cancelled immediately."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmCancel(false)}>
              Keep order
            </Button>
            <Button variant="danger" onClick={onCancel} loading={cancelling}>
              Yes, cancel
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">
          {order.restaurant_name} · {formatRupees(order.total_amount)}
        </p>
      </Modal>
    </AppLayout>
  )
}
