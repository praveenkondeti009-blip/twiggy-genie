import { useState } from 'react'
import { Button } from '../components/Button.jsx'
import { ErrorAlert, FormField, TextInput } from '../components/Form.jsx'
import { Logo } from '../components/Logo.jsx'
import { useAuth } from '../context/authStore.js'
import { useRouter } from '../router/routerStore.js'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function LoginPage() {
  const { login } = useAuth()
  const { navigate } = useRouter()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [loading, setLoading] = useState(false)

  const validate = () => {
    const next = {}
    if (!email.trim()) {
      next.email = 'Email is required'
    } else if (!EMAIL_RE.test(email.trim())) {
      next.email = 'Enter a valid email address'
    }
    if (!password) next.password = 'Password is required'
    setErrors(next)
    return Object.keys(next).length === 0
  }

  const onSubmit = async (event) => {
    event.preventDefault()
    setFormError(null)
    if (!validate()) return
    setLoading(true)
    try {
      await login(email.trim(), password)
      navigate('/dashboard')
    } catch (err) {
      setFormError(err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-b from-orange-50 to-white px-4 py-10">
      <div className="w-full max-w-md">
        <button
          type="button"
          onClick={() => navigate('/')}
          className="mx-auto mb-6 flex items-center justify-center"
        >
          <Logo size={40} withWord />
        </button>

        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h1 className="text-xl font-bold text-slate-900">Welcome back</h1>
          <p className="mt-1 text-sm text-slate-500">Log in to keep ordering with the Genie.</p>

          <form className="mt-5 space-y-4" onSubmit={onSubmit} noValidate>
            {formError && <ErrorAlert>{formError}</ErrorAlert>}

            <FormField label="Email" htmlFor="login-email" error={errors.email}>
              <TextInput
                id="login-email"
                type="email"
                autoComplete="email"
                value={email}
                error={Boolean(errors.email)}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@example.com"
              />
            </FormField>

            <FormField label="Password" htmlFor="login-password" error={errors.password}>
              <TextInput
                id="login-password"
                type="password"
                autoComplete="current-password"
                value={password}
                error={Boolean(errors.password)}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="••••••••"
              />
            </FormField>

            <Button type="submit" loading={loading} className="w-full" size="lg">
              Log in
            </Button>
          </form>

          <p className="mt-4 text-center text-sm text-slate-500">
            New here?{' '}
            <button
              type="button"
              onClick={() => navigate('/signup')}
              className="font-semibold text-orange-600 hover:underline"
            >
              Create an account
            </button>
          </p>
        </div>
      </div>
    </div>
  )
}
