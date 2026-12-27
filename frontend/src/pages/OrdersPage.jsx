import { useEffect, useState } from 'react'
import { AppLayout } from '../components/AppLayout.jsx'
import { Button } from '../components/Button.jsx'
import { EmptyState } from '../components/EmptyState.jsx'
import { ErrorAlert } from '../components/Form.jsx'
import { StatusBadge } from '../components/StatusBadge.jsx'
import { listOrders } from '../api/endpoints.js'
import { useRouter } from '../router/routerStore.js'
import { formatDateTime, formatRupees } from '../lib/format.js'

const ACTIVE_STATUSES = ['placed', 'accepted', 'preparing', 'out_for_delivery', 'cancelled']

function OrderRow({ order, onOpen }) {
  const itemCount = (order.items || []).reduce((sum, item) => sum + (item.quantity || 0), 0)

  return (
    <button
      type="button"
      onClick={() => onOpen(order.id)}
      className="flex w-full flex-col gap-2 rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-sm transition hover:border-orange-200 hover:shadow-md"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate font-semibold text-slate-900">{order.restaurant_name}</h3>
          <p className="text-xs text-slate-500">
            Order #{order.id} · {formatDateTime(order.placed_at)}
          </p>
        </div>
        <StatusBadge status={order.status} />
      </div>

      <ul className="space-y-0.5 text-sm text-slate-600">
        {(order.items || []).slice(0, 2).map((item) => (
          <li key={item.dish_id} className="truncate">
            {item.quantity} × {item.dish_name}
          </li>
        ))}
        {(order.items || []).length > 2 && (
          <li className="text-xs text-slate-400">+{order.items.length - 2} more items</li>
        )}
      </ul>

      <div className="flex items-center justify-between border-t border-slate-100 pt-2">
        <span className="text-xs text-slate-500">{itemCount} items</span>
        <span className="font-bold text-slate-900">{formatRupees(order.total_amount)}</span>
      </div>
    </button>
  )
}

export function OrdersPage() {
  const { navigate } = useRouter()
  const [orders, setOrders] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    let active = true
    ;(async () => {
      setLoading(true)
      setError(null)
      try {
        const data = await listOrders()
        if (active) setOrders(data.items || [])
      } catch (err) {
        if (active) setError(err.message)
      } finally {
        if (active) setLoading(false)
      }
    })()
    return () => {
      active = false
    }
  }, [])

  const activeOrders = orders.filter((order) => ACTIVE_STATUSES.includes(order.status))
  const pastOrders = orders.filter((order) => !ACTIVE_STATUSES.includes(order.status))

  return (
    <AppLayout>
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Your orders</h1>
            <p className="mt-1 text-sm text-slate-500">Track live orders and revisit past ones.</p>
          </div>
          <Button variant="secondary" onClick={() => navigate('/dashboard')}>
            Order something new
          </Button>
        </div>

        {error && <ErrorAlert>{error}</ErrorAlert>}

        {loading ? (
          <p className="text-sm text-slate-400">Loading your orders…</p>
        ) : orders.length === 0 ? (
          <EmptyState
            emoji="🧾"
            title="No orders yet"
            description="When you confirm an order with the Genie, it will show up here."
            action={
              <Button onClick={() => navigate('/dashboard')}>Start an order</Button>
            }
          />
        ) : (
          <div className="space-y-6">
            {activeOrders.length > 0 && (
              <section>
                <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-400">
                  Active
                </h2>
                <div className="grid gap-3 sm:grid-cols-2">
                  {activeOrders.map((order) => (
                    <OrderRow key={order.id} order={order} onOpen={(id) => navigate(`/orders/${id}`)} />
                  ))}
                </div>
              </section>
            )}

            {pastOrders.length > 0 && (
              <section>
                <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-slate-400">
                  Past
                </h2>
                <div className="grid gap-3 sm:grid-cols-2">
                  {pastOrders.map((order) => (
                    <OrderRow key={order.id} order={order} onOpen={(id) => navigate(`/orders/${id}`)} />
                  ))}
                </div>
              </section>
            )}
          </div>
        )}
      </div>
    </AppLayout>
  )
}
