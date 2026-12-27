import { useEffect, useRef, useState } from 'react'
import { Badge } from '../components/Badge.jsx'
import { Button } from '../components/Button.jsx'
import { CartPanel } from '../components/CartPanel.jsx'
import { ChatBubble } from '../components/ChatMessage.jsx'
import { ChatComposer } from '../components/ChatComposer.jsx'
import { Drawer } from '../components/Drawer.jsx'
import { Logo } from '../components/Logo.jsx'
import { Modal } from '../components/Modal.jsx'
import { OrderPreviewCard } from '../components/OrderPreviewCard.jsx'
import { SuggestionChips } from '../components/SuggestionChips.jsx'
import { ToolActivityPanel } from '../components/ToolActivityPanel.jsx'
import { ToolMessage } from '../components/ToolMessage.jsx'
import { useAuth } from '../context/authStore.js'
import { useCart } from '../context/cartStore.js'
import { useRouter } from '../router/routerStore.js'
import { useChat } from '../hooks/useChat.js'
import { SUGGESTIONS } from '../lib/constants.js'
import { formatDateTime } from '../lib/format.js'

const NAV_LINKS = [
  { to: '/dashboard', label: 'Dashboard' },
  { to: '/orders', label: 'Orders' },
  { to: '/browse', label: 'Browse' },
  { to: '/profile', label: 'Profile' },
]

export function DashboardPage() {
  const { user, logout } = useAuth()
  const cartCtx = useCart()
  const { navigate } = useRouter()
  const inputRef = useRef(null)
  const bottomRef = useRef(null)

  const [leftOpen, setLeftOpen] = useState(false)
  const [rightOpen, setRightOpen] = useState(false)
  const [addingId, setAddingId] = useState(null)
  const [confirmDelete, setConfirmDelete] = useState(null)

  const chat = useChat({
    onCartUpdated: (cart) => cartCtx.setCart(cart),
    onOrderPlaced: () => {
      cartCtx.setCart(null)
      cartCtx.load()
    },
  })

  const { loadConversations } = chat

  useEffect(() => {
    loadConversations()
  }, [loadConversations])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: 'end' })
  }, [chat.messages, chat.preview, chat.streaming])

  const handleSend = (text) => {
    setLeftOpen(false)
    chat.sendMessage(text)
  }

  const handleSuggestion = (text) => {
    chat.sendMessage(text)
  }

  const addDish = async (dish) => {
    setAddingId(dish.id)
    try {
      await cartCtx.add(dish.id, 1)
    } catch {
      // surfaced by the cart panel error state
    } finally {
      setAddingId(null)
    }
  }

  const editCart = () => {
    setRightOpen(true)
    inputRef.current?.focus()
  }

  const openRestaurant = (id) => navigate(`/restaurants/${id}`)

  const conversationList = (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="p-3">
        <Button
          className="w-full"
          onClick={async () => {
            await chat.startNewConversation()
            setLeftOpen(false)
          }}
        >
          + New chat
        </Button>
      </div>
      <div className="tg-scroll min-h-0 flex-1 overflow-y-auto px-2">
        <p className="px-2 py-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
          Conversations
        </p>
        {chat.conversations.length === 0 ? (
          <p className="px-2 py-2 text-sm text-slate-400">No conversations yet.</p>
        ) : (
          <ul className="space-y-0.5">
            {chat.conversations.map((conversation) => (
              <li key={conversation.id} className="group flex items-center gap-1">
                <button
                  type="button"
                  onClick={async () => {
                    await chat.openConversation(conversation.id)
                    setLeftOpen(false)
                  }}
                  className={`min-w-0 flex-1 rounded-xl px-3 py-2 text-left text-sm transition ${
                    chat.activeId === conversation.id
                      ? 'bg-orange-50 text-orange-700'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  <span className="block truncate font-medium">{conversation.title}</span>
                  <span className="block text-xs text-slate-400">
                    {formatDateTime(conversation.last_message_at)}
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmDelete(conversation)}
                  className="rounded-lg p-1.5 text-slate-300 opacity-0 transition hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100"
                  aria-label={`Delete ${conversation.title}`}
                >
                  🗑
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <nav className="border-t border-slate-100 p-3">
        <div className="flex flex-col gap-1">
          {NAV_LINKS.map((link) => (
            <button
              key={link.to}
              type="button"
              onClick={() => {
                setLeftOpen(false)
                navigate(link.to)
              }}
              className="rounded-xl px-3 py-2 text-left text-sm font-medium text-slate-600 transition hover:bg-slate-100"
            >
              {link.label}
            </button>
          ))}
        </div>
        <div className="mt-3 rounded-xl bg-slate-50 p-3">
          <p className="truncate text-sm font-medium text-slate-700">{user?.full_name || 'You'}</p>
          <p className="truncate text-xs text-slate-400">{user?.email}</p>
          <button
            type="button"
            onClick={logout}
            className="mt-2 w-full rounded-lg bg-white px-3 py-1.5 text-sm font-semibold text-slate-700 ring-1 ring-inset ring-slate-200 transition hover:bg-slate-100"
          >
            Log out
          </button>
        </div>
      </nav>
    </div>
  )

  const sidebar = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2 border-b border-slate-100 px-4 py-3">
        <Logo size={30} withWord />
      </div>
      {conversationList}
    </div>
  )

  const rightPanel = (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex min-h-0 flex-1 flex-col border-b border-slate-100">
        <CartPanel
          cart={cartCtx.cart}
          user={user}
          busy={cartCtx.busy}
          onUpdateQuantity={cartCtx.updateQuantity}
          onRemove={cartCtx.remove}
          onClear={cartCtx.clear}
          onBrowse={() => navigate('/browse')}
          onReview={() => handleSend('Please review my cart and show me the order total.')}
        />
      </div>
      <div className="flex min-h-0 flex-1 flex-col">
        <ToolActivityPanel events={chat.toolEvents} streaming={chat.streaming} />
      </div>
    </div>
  )

  const showWelcome = chat.messages.length === 0

  return (
    <div className="flex h-screen overflow-hidden bg-orange-50/40">
      <aside className="hidden w-72 shrink-0 flex-col border-r border-slate-200 bg-white lg:flex">
        {sidebar}
      </aside>

      <main className="flex min-w-0 flex-1 flex-col bg-white">
        <header className="flex items-center gap-2 border-b border-slate-100 px-3 py-2.5">
          <button
            type="button"
            onClick={() => setLeftOpen(true)}
            className="rounded-xl border border-slate-200 p-2 text-slate-600 lg:hidden"
            aria-label="Open conversations"
          >
            <svg className="h-5 w-5" viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path d="M3 6h14M3 10h14M3 14h14" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
            </svg>
          </button>
          <div className="flex items-center gap-2 lg:hidden">
            <Logo size={26} />
            <span className="text-sm font-bold text-slate-800">Twiggy Genie</span>
          </div>
          <div className="hidden min-w-0 lg:block">
            <p className="truncate text-sm font-semibold text-slate-800">
              {chat.activeId
                ? chat.conversations.find((c) => c.id === chat.activeId)?.title || 'Chat'
                : 'New conversation'}
            </p>
            <p className="text-xs text-slate-400">Describe what you want — the Genie does the rest.</p>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <button
              type="button"
              onClick={() => setRightOpen(true)}
              className="relative rounded-xl border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-700 xl:hidden"
            >
              🛒
              {(cartCtx.cart?.item_count ?? 0) > 0 && (
                <span className="absolute -right-1.5 -top-1.5">
                  <Badge tone="orange">{cartCtx.cart.item_count}</Badge>
                </span>
              )}
            </button>
          </div>
        </header>

        <div className="tg-scroll min-h-0 flex-1 overflow-y-auto bg-orange-50/40 px-4 py-5">
          <div className="mx-auto flex max-w-2xl flex-col gap-3">
            {showWelcome ? (
              <div className="rounded-3xl border border-orange-100 bg-white p-6 text-center shadow-sm">
                <div className="mx-auto flex h-14 w-14 items-center justify-center">
                  <Logo size={52} />
                </div>
                <h2 className="mt-2 text-xl font-bold text-slate-900">What can I get you?</h2>
                <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">
                  Tell me what you&apos;re craving, your city and your budget. I&apos;ll find dishes,
                  build the cart and show you a preview to confirm.
                </p>
                <SuggestionChips
                  suggestions={SUGGESTIONS.slice(0, 4)}
                  onPick={handleSuggestion}
                  className="mt-5 justify-center"
                />
              </div>
            ) : (
              chat.messages.map((message) =>
                message.role === 'tool' ? (
                  <ToolMessage
                    key={message.id}
                    message={message}
                    onOpenRestaurant={openRestaurant}
                    onAddDish={addDish}
                    addingId={addingId}
                  />
                ) : (
                  <ChatBubble
                    key={message.id}
                    role={message.role}
                    content={message.content}
                    streaming={message.streaming}
                  />
                ),
              )
            )}

            {chat.preview && (
              <OrderPreviewCard
                preview={chat.preview}
                pending={chat.pending}
                busy={chat.streaming}
                onConfirm={(approveHighValue) => chat.confirmPending(approveHighValue)}
                onReject={() => chat.rejectPending()}
                onEdit={editCart}
              />
            )}

            {chat.lastOrder && (() => {
              const lastOrderId = chat.lastOrder.order_id ?? chat.lastOrder.id
              return (
                <div className="flex items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 px-4 py-3">
                  <div>
                    <p className="text-sm font-semibold text-emerald-800">
                      Order #{lastOrderId} placed
                    </p>
                    <p className="text-xs text-emerald-700">{chat.lastOrder.restaurant_name}</p>
                  </div>
                  <Button
                    size="sm"
                    disabled={!lastOrderId}
                    onClick={() => navigate(`/orders/${lastOrderId}`)}
                  >
                    Track order
                  </Button>
                </div>
              )
            })()}

            {chat.error && (
              <div className="flex items-start justify-between gap-3 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3">
                <p className="text-sm font-medium text-rose-700">{chat.error}</p>
                <button
                  type="button"
                  onClick={() => chat.setError(null)}
                  className="text-rose-400 hover:text-rose-600"
                  aria-label="Dismiss error"
                >
                  ✕
                </button>
              </div>
            )}

            <div ref={bottomRef} />
          </div>
        </div>

        <ChatComposer
          onSend={handleSend}
          onStop={chat.stop}
          streaming={chat.streaming}
          inputRef={inputRef}
        />
      </main>

      <aside className="hidden w-80 shrink-0 flex-col border-l border-slate-200 bg-white xl:flex">
        {rightPanel}
      </aside>

      <Drawer open={leftOpen} onClose={() => setLeftOpen(false)} title="Conversations" side="left">
        {sidebar}
      </Drawer>

      <Drawer open={rightOpen} onClose={() => setRightOpen(false)} title="Cart & activity" side="right">
        {rightPanel}
      </Drawer>

      <Modal
        open={Boolean(confirmDelete)}
        onClose={() => setConfirmDelete(null)}
        title="Delete conversation?"
        description="This permanently removes the chat history for this conversation."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmDelete(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              onClick={async () => {
                const target = confirmDelete
                setConfirmDelete(null)
                if (target) await chat.removeConversation(target.id)
              }}
            >
              Delete
            </Button>
          </>
        }
      >
        <p className="text-sm text-slate-600">{confirmDelete?.title}</p>
      </Modal>
    </div>
  )
}
