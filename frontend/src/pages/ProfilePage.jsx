import { useEffect, useState } from 'react'
import { AppLayout } from '../components/AppLayout.jsx'
import { Button } from '../components/Button.jsx'
import { Badge } from '../components/Badge.jsx'
import { ErrorAlert, FormField, Select, TextInput } from '../components/Form.jsx'
import { useAuth } from '../context/authStore.js'
import { clearMemory, getMemory } from '../api/endpoints.js'
import { ALLERGENS, CITIES, DIETS } from '../lib/constants.js'
import { formatDateTime, formatRupees } from '../lib/format.js'
import { getDeliveryAddress, setDeliveryAddress } from '../lib/prefs.js'

function PreferenceMemory() {
  const [memory, setMemory] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [clearing, setClearing] = useState(false)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      setMemory(await getMemory())
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    load()
  }, [])

  const onClear = async () => {
    setClearing(true)
    setError(null)
    try {
      setMemory(await clearMemory())
    } catch (err) {
      setError(err.message)
    } finally {
      setClearing(false)
    }
  }

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold text-slate-900">Preference memory</h2>
        <Button variant="secondary" size="sm" onClick={onClear} loading={clearing} disabled={loading}>
          Clear memory
        </Button>
      </div>
      <p className="mt-1 text-sm text-slate-500">
        The Genie remembers cuisines and restaurants you order from. These are suggestions only and
        never override your diet, allergens or budget.
      </p>

      {error && <ErrorAlert className="mt-3">{error}</ErrorAlert>}

      {loading ? (
        <p className="mt-4 text-sm text-slate-400">Loading…</p>
      ) : memory ? (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap gap-2 text-sm">
            <Badge tone="orange">{memory.orders_considered} orders considered</Badge>
            {memory.average_spend != null && (
              <Badge>Avg spend {formatRupees(memory.average_spend)}</Badge>
            )}
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
              Top cuisines
            </p>
            <div className="mt-1 flex flex-wrap gap-2">
              {memory.top_cuisines?.length ? (
                memory.top_cuisines.map((cuisine) => (
                  <Badge key={cuisine} tone="amber">
                    {cuisine}
                  </Badge>
                ))
              ) : (
                <span className="text-sm text-slate-400">Nothing remembered yet.</span>
              )}
            </div>
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
              Top restaurants
            </p>
            <div className="mt-1 flex flex-wrap gap-2">
              {memory.top_restaurants?.length ? (
                memory.top_restaurants.map((restaurant) => (
                  <Badge key={restaurant} tone="blue">
                    {restaurant}
                  </Badge>
                ))
              ) : (
                <span className="text-sm text-slate-400">Nothing remembered yet.</span>
              )}
            </div>
          </div>
          {memory.memory_reset_at && (
            <p className="text-xs text-slate-400">
              Last cleared {formatDateTime(memory.memory_reset_at)}
            </p>
          )}
        </div>
      ) : null}
    </section>
  )
}

export function ProfilePage() {
  const { user, updateProfile } = useAuth()
  const [form, setForm] = useState({
    full_name: '',
    city: '',
    delivery_address: '',
    diet: '',
    budget: '',
    allergens: [],
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    if (user) {
      const aliasMap = { peanuts: 'peanut', tree_nuts: 'tree_nut', eggs: 'egg' }
      const normalized = Array.from(
        new Set((user.allergens || []).map((a) => aliasMap[a] || a)),
      )
      setForm({
        full_name: user.full_name || '',
        city: user.city || '',
        delivery_address: getDeliveryAddress(),
        diet: user.diet || '',
        budget: user.budget != null ? String(user.budget) : '',
        allergens: normalized,
      })
    }
  }, [user])

  const update = (field) => (event) =>
    setForm((prev) => ({ ...prev, [field]: event.target.value }))

  const toggleAllergen = (allergen) =>
    setForm((prev) => ({
      ...prev,
      allergens: prev.allergens.includes(allergen)
        ? prev.allergens.filter((item) => item !== allergen)
        : [...prev.allergens, allergen],
    }))

  const onSubmit = async (event) => {
    event.preventDefault()
    setError(null)
    setSaved(false)
    setSaving(true)
    try {
      const payload = {
        full_name: form.full_name.trim() || null,
        city: form.city || null,
        diet: form.diet || null,
        budget: form.budget === '' ? null : Number(form.budget),
        allergens: form.allergens,
      }
      await updateProfile(payload)
      setDeliveryAddress(form.delivery_address.trim())
      setSaved(true)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <AppLayout>
      <div className="mx-auto max-w-3xl space-y-6">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Profile & preferences</h1>
          <p className="mt-1 text-sm text-slate-500">
            Keep your diet, allergens and budget up to date so the Genie can order safely for you.
          </p>
        </div>

        <form onSubmit={onSubmit} className="space-y-5">
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="font-semibold text-slate-900">Account</h2>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <FormField label="Full name" htmlFor="profile-name">
                <TextInput
                  id="profile-name"
                  value={form.full_name}
                  onChange={update('full_name')}
                  placeholder="Your name"
                />
              </FormField>
              <FormField label="Email" htmlFor="profile-email" hint="Email cannot be changed">
                <TextInput id="profile-email" value={user?.email || ''} disabled />
              </FormField>
              <FormField label="City" htmlFor="profile-city">
                <Select id="profile-city" value={form.city} onChange={update('city')}>
                  <option value="">No default city</option>
                  {CITIES.map((city) => (
                    <option key={city} value={city}>
                      {city}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField
                label="Delivery address"
                htmlFor="profile-address"
                hint="Saved on this device for order reviews"
              >
                <TextInput
                  id="profile-address"
                  value={form.delivery_address}
                  onChange={update('delivery_address')}
                  placeholder="Flat, street, area, pincode"
                />
              </FormField>
            </div>
          </section>

          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="font-semibold text-slate-900">Food preferences</h2>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <FormField label="Diet" htmlFor="profile-diet">
                <Select id="profile-diet" value={form.diet} onChange={update('diet')}>
                  <option value="">No preference</option>
                  {DIETS.map((diet) => (
                    <option key={diet.value} value={diet.value}>
                      {diet.label}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField label="Default budget (₹)" htmlFor="profile-budget">
                <TextInput
                  id="profile-budget"
                  type="number"
                  min="0"
                  value={form.budget}
                  onChange={update('budget')}
                  placeholder="e.g. 500"
                />
              </FormField>
            </div>

            <div className="mt-4">
              <p className="mb-2 text-sm font-medium text-slate-700">Allergens to avoid</p>
              <div className="flex flex-wrap gap-2">
                {ALLERGENS.map((allergen) => {
                  const active = form.allergens.includes(allergen)
                  return (
                    <button
                      key={allergen}
                      type="button"
                      onClick={() => toggleAllergen(allergen)}
                      className={`rounded-full px-3 py-1.5 text-sm font-medium transition ${
                        active
                          ? 'bg-rose-100 text-rose-700 ring-1 ring-inset ring-rose-300'
                          : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                      }`}
                    >
                      {allergen}
                    </button>
                  )
                })}
              </div>
            </div>
          </section>

          {error && <ErrorAlert>{error}</ErrorAlert>}
          {saved && !error && (
            <div className="rounded-xl bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200">
              Preferences saved.
            </div>
          )}

          <Button type="submit" loading={saving} size="lg">
            Save preferences
          </Button>
        </form>

        <PreferenceMemory />
      </div>
    </AppLayout>
  )
}
