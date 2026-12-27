import { useState } from 'react'
import { Button } from '../components/Button.jsx'
import { ErrorAlert, FormField, Select, TextInput } from '../components/Form.jsx'
import { Logo } from '../components/Logo.jsx'
import { CITIES } from '../lib/constants.js'
import { useAuth } from '../context/authStore.js'
import { useRouter } from '../router/routerStore.js'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function SignupPage() {
  const { signup } = useAuth()
  const { navigate } = useRouter()
  const [form, setForm] = useState({
    full_name: '',
    email: '',
    city: '',
    password: '',
    confirm: '',
  })
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [loading, setLoading] = useState(false)

  const update = (field) => (event) => setForm((prev) => ({ ...prev, [field]: event.target.value }))

  const validate = () => {
    const next = {}
    if (!form.email.trim()) {
      next.email = 'Email is required'
    } else if (!EMAIL_RE.test(form.email.trim())) {
      next.email = 'Enter a valid email address'
    }
    if (!form.password) {
      next.password = 'Password is required'
    } else if (form.password.length < 8) {
      next.password = 'Password must be at least 8 characters'
    }
    if (form.confirm !== form.password) {
      next.confirm = 'Passwords do not match'
    }
    setErrors(next)
    return Object.keys(next).length === 0
  }

  const onSubmit = async (event) => {
    event.preventDefault()
    setFormError(null)
    if (!validate()) return

    const payload = {
      email: form.email.trim(),
      password: form.password,
    }
    if (form.full_name.trim()) payload.full_name = form.full_name.trim()
    if (form.city) payload.city = form.city

    setLoading(true)
    try {
      await signup(payload)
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
          <h1 className="text-xl font-bold text-slate-900">Create your account</h1>
          <p className="mt-1 text-sm text-slate-500">
            Start ordering with the Genie. You can refine your preferences later.
          </p>

          <form className="mt-5 space-y-4" onSubmit={onSubmit} noValidate>
            {formError && <ErrorAlert>{formError}</ErrorAlert>}

            <FormField label="Full name" htmlFor="signup-name" hint="Optional">
              <TextInput
                id="signup-name"
                value={form.full_name}
                onChange={update('full_name')}
                placeholder="Asha Menon"
                autoComplete="name"
              />
            </FormField>

            <FormField label="Email" htmlFor="signup-email" error={errors.email}>
              <TextInput
                id="signup-email"
                type="email"
                value={form.email}
                error={Boolean(errors.email)}
                onChange={update('email')}
                placeholder="you@example.com"
                autoComplete="email"
              />
            </FormField>

            <FormField label="City" htmlFor="signup-city" hint="Your default search city">
              <Select id="signup-city" value={form.city} onChange={update('city')}>
                <option value="">Select a city (optional)</option>
                {CITIES.map((city) => (
                  <option key={city} value={city}>
                    {city}
                  </option>
                ))}
              </Select>
            </FormField>

            <FormField
              label="Password"
              htmlFor="signup-password"
              error={errors.password}
              hint="At least 8 characters"
            >
              <TextInput
                id="signup-password"
                type="password"
                value={form.password}
                error={Boolean(errors.password)}
                onChange={update('password')}
                placeholder="••••••••"
                autoComplete="new-password"
              />
            </FormField>

            <FormField label="Confirm password" htmlFor="signup-confirm" error={errors.confirm}>
              <TextInput
                id="signup-confirm"
                type="password"
                value={form.confirm}
                error={Boolean(errors.confirm)}
                onChange={update('confirm')}
                placeholder="••••••••"
                autoComplete="new-password"
              />
            </FormField>

            <Button type="submit" loading={loading} className="w-full" size="lg">
              Create account
            </Button>
          </form>

          <p className="mt-4 text-center text-sm text-slate-500">
            Already have an account?{' '}
            <button
              type="button"
              onClick={() => navigate('/login')}
              className="font-semibold text-orange-600 hover:underline"
            >
              Log in
            </button>
          </p>
        </div>
      </div>
    </div>
  )
}
