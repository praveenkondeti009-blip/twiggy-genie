import { useEffect } from 'react'
import { Logo } from './components/Logo.jsx'
import { Button } from './components/Button.jsx'
import { EmptyState } from './components/EmptyState.jsx'
import { useAuth } from './context/authStore.js'
import { matchPattern, useRouter } from './router/routerStore.js'
import { LandingPage } from './pages/LandingPage.jsx'
import { LoginPage } from './pages/LoginPage.jsx'
import { SignupPage } from './pages/SignupPage.jsx'
import { DashboardPage } from './pages/DashboardPage.jsx'
import { OrdersPage } from './pages/OrdersPage.jsx'
import { OrderTrackingPage } from './pages/OrderTrackingPage.jsx'
import { BrowsePage } from './pages/BrowsePage.jsx'
import { RestaurantMenuPage } from './pages/RestaurantMenuPage.jsx'
import { ProfilePage } from './pages/ProfilePage.jsx'

const PUBLIC_PATHS = new Set(['/', '/login', '/signup'])

function Splash() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-gradient-to-b from-orange-50 to-white">
      <Logo size={52} />
      <div className="h-1 w-24 overflow-hidden rounded-full bg-orange-100">
        <div className="h-full w-1/2 animate-pulse rounded-full bg-orange-500" />
      </div>
    </div>
  )
}

function NotFound({ onHome }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-orange-50/40 px-4">
      <EmptyState
        emoji="🧭"
        title="Page not found"
        description="That page doesn't exist. Let's get you back on track."
        action={<Button onClick={onHome}>Go to dashboard</Button>}
      />
    </div>
  )
}

function renderRoute(path, navigate) {
  if (path === '/dashboard') return <DashboardPage />
  if (path === '/profile') return <ProfilePage />
  if (path === '/orders') return <OrdersPage />
  if (path === '/browse') return <BrowsePage />

  const orderMatch = matchPattern(path, '/orders/:id')
  if (orderMatch) return <OrderTrackingPage orderId={orderMatch.id} />

  const restaurantMatch = matchPattern(path, '/restaurants/:id')
  if (restaurantMatch) return <RestaurantMenuPage restaurantId={restaurantMatch.id} />

  return <NotFound onHome={() => navigate('/dashboard')} />
}

export default function App() {
  const { isAuthenticated, loading } = useAuth()
  const { path, navigate } = useRouter()

  const isPublic = PUBLIC_PATHS.has(path)

  useEffect(() => {
    if (loading) return
    if (isAuthenticated && (path === '/login' || path === '/signup')) {
      navigate('/dashboard', { replace: true })
      return
    }
    if (!isAuthenticated && !isPublic) {
      navigate('/login', { replace: true })
    }
  }, [loading, isAuthenticated, path, isPublic, navigate])

  if (loading) return <Splash />
  if (path === '/login') return <LoginPage />
  if (path === '/signup') return <SignupPage />
  if (path === '/') return isAuthenticated ? <DashboardPage /> : <LandingPage />
  if (!isAuthenticated) return <Splash />

  return renderRoute(path, navigate)
}
