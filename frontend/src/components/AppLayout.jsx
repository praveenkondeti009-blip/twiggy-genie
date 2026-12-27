import { useState } from 'react'
import { Badge } from './Badge.jsx'
import { CartPanel } from './CartPanel.jsx'
import { Drawer } from './Drawer.jsx'
import { Logo } from './Logo.jsx'
import { useAuth } from '../context/authStore.js'
import { useCart } from '../context/cartStore.js'
import { useRouter } from '../router/routerStore.js'

const LINKS = [
  { to: '/dashboard', label: 'Dashboard' },
  { to: '/orders', label: 'Orders' },
  { to: '/browse', label: 'Browse' },
  { to: '/profile', label: 'Profile' },
]

function isActive(path, to) {
  return path === to || path.startsWith(`${to}/`)
}

export function AppLayout({ children }) {
  const { user, logout } = useAuth()
  const { cart, busy, updateQuantity, remove, clear } = useCart()
  const { path, navigate } = useRouter()
  const [cartOpen, setCartOpen] = useState(false)
  const [navOpen, setNavOpen] = useState(false)

  const itemCount = cart?.item_count ?? cart?.items?.length ?? 0

  const go = (to) => {
    setNavOpen(false)
    navigate(to)
  }

  const navList = (
    <nav className="flex flex-col gap-1 p-3">
      {LINKS.map((link) => (
        <button
          key={link.to}
          type="button"
          onClick={() => go(link.to)}
          className={`rounded-xl px-3 py-2 text-left text-sm font-medium transition ${
            isActive(path, link.to)
              ? 'bg-orange-50 text-orange-700'
              : 'text-slate-600 hover:bg-slate-100'
          }`}
        >
          {link.label}
        </button>
      ))}
    </nav>
  )

  return (
    <div className="flex min-h-screen flex-col bg-orange-50/40">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex w-full max-w-6xl items-center gap-3 px-4 py-3">
          <button type="button" onClick={() => go('/dashboard')} className="shrink-0">
            <Logo size={32} withWord />
          </button>

          <nav className="ml-4 hidden items-center gap-1 md:flex">
            {LINKS.map((link) => (
              <button
                key={link.to}
                type="button"
                onClick={() => go(link.to)}
                className={`rounded-xl px-3 py-1.5 text-sm font-medium transition ${
                  isActive(path, link.to)
                    ? 'bg-orange-50 text-orange-700'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                {link.label}
              </button>
            ))}
          </nav>

          <div className="ml-auto flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={() => setCartOpen(true)}
              className="relative shrink-0 whitespace-nowrap rounded-xl border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-700 transition hover:bg-slate-50"
            >
              🛒 Cart
              {itemCount > 0 && (
                <span className="absolute -right-1.5 -top-1.5">
                  <Badge tone="orange">{itemCount}</Badge>
                </span>
              )}
            </button>

            <div className="hidden shrink-0 items-center gap-2 sm:flex">
              <span className="max-w-[160px] truncate text-sm text-slate-500">{user?.email}</span>
              <button
                type="button"
                onClick={logout}
                className="shrink-0 whitespace-nowrap rounded-xl px-3 py-1.5 text-sm font-medium text-slate-600 transition hover:bg-slate-100"
              >
                Log out
              </button>
            </div>

            <button
              type="button"
              onClick={() => setNavOpen(true)}
              className="rounded-xl border border-slate-200 p-2 text-slate-600 transition hover:bg-slate-50 md:hidden"
              aria-label="Open menu"
            >
              <svg className="h-5 w-5" viewBox="0 0 20 20" fill="none" aria-hidden="true">
                <path
                  d="M3 6h14M3 10h14M3 14h14"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                />
              </svg>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">{children}</main>

      <Drawer open={navOpen} onClose={() => setNavOpen(false)} title="Menu" side="left">
        {navList}
        <div className="border-t border-slate-100 p-3">
          <p className="truncate text-sm text-slate-500">{user?.email}</p>
          <button
            type="button"
            onClick={logout}
            className="mt-2 w-full rounded-xl bg-slate-900 px-3 py-2 text-sm font-semibold text-white"
          >
            Log out
          </button>
        </div>
      </Drawer>

      <Drawer open={cartOpen} onClose={() => setCartOpen(false)} title="Your cart" side="right">
        <CartPanel
          cart={cart}
          user={user}
          busy={busy}
          onUpdateQuantity={updateQuantity}
          onRemove={remove}
          onClear={clear}
          onBrowse={() => {
            setCartOpen(false)
            navigate('/browse')
          }}
          onReview={() => {
            setCartOpen(false)
            navigate('/dashboard')
          }}
        />
      </Drawer>
    </div>
  )
}
