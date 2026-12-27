import { Button } from '../components/Button.jsx'
import { Logo } from '../components/Logo.jsx'
import { SuggestionChips } from '../components/SuggestionChips.jsx'
import { HERO_CHIPS, TAGLINE } from '../lib/constants.js'
import { useRouter } from '../router/routerStore.js'

const FEATURES = [
  {
    emoji: '💬',
    title: 'Natural-language ordering',
    body: 'Describe your craving in plain English — or Hinglish. No filters to fiddle with.',
  },
  {
    emoji: '🥗',
    title: 'Dietary & allergen safety',
    body: 'Veg, non-veg, Jain and eggetarian plus allergen screening are enforced on every search.',
  },
  {
    emoji: '💰',
    title: 'Budget guardrails',
    body: 'See items, fees and taxes before you confirm, with clear over-budget warnings.',
  },
  {
    emoji: '🛵',
    title: 'Live order tracking',
    body: 'Follow each order from placed to out-for-delivery to delivered, in real time.',
  },
  {
    emoji: '🔧',
    title: 'MCP-powered tools',
    body: 'Every search and cart action runs through audited MCP tools you can watch.',
  },
  {
    emoji: '✋',
    title: 'You stay in control',
    body: 'The Genie never places an order without your explicit confirmation.',
  },
]

const STEPS = [
  { title: 'Tell the Genie', body: 'Say what you want, where you are and your budget.' },
  { title: 'It searches real data', body: 'Restaurants and menus are queried live via MCP tools.' },
  { title: 'Review & confirm', body: 'Check the itemised preview, then confirm the order.' },
  { title: 'Track to your door', body: 'Watch the status update until delivery.' },
]

export function LandingPage() {
  const { navigate } = useRouter()

  return (
    <div className="min-h-screen bg-gradient-to-b from-orange-50 to-white">
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-5">
        <Logo size={36} withWord />
        <div className="flex items-center gap-2">
          <Button variant="ghost" onClick={() => navigate('/login')}>
            Log in
          </Button>
          <Button onClick={() => navigate('/signup')}>Sign up</Button>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl px-4">
        <section className="grid items-center gap-10 py-12 md:grid-cols-2 md:py-16">
          <div>
            <span className="inline-flex items-center gap-2 rounded-full bg-orange-100 px-3 py-1 text-xs font-semibold text-orange-700">
              🧞 AI food ordering
            </span>
            <h1 className="mt-4 text-4xl font-extrabold leading-tight tracking-tight text-slate-900 sm:text-5xl">
              Order food by just{' '}
              <span className="bg-gradient-to-r from-orange-500 to-amber-500 bg-clip-text text-transparent">
                talking to it
              </span>
            </h1>
            <p className="mt-4 max-w-lg text-lg text-slate-600">{TAGLINE}</p>
            <div className="mt-6 flex flex-wrap gap-3">
              <Button size="lg" onClick={() => navigate('/signup')}>
                Start Ordering
              </Button>
              <Button size="lg" variant="secondary" onClick={() => navigate('/login')}>
                I already have an account
              </Button>
            </div>
            <div className="mt-6">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
                Try asking
              </p>
              <SuggestionChips suggestions={HERO_CHIPS} onPick={() => navigate('/signup')} />
            </div>
          </div>

          <div className="relative">
            <div className="rounded-3xl border border-orange-100 bg-white p-5 shadow-xl">
              <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
                <Logo size={28} />
                <span className="text-sm font-semibold text-slate-700">Twiggy Genie</span>
              </div>
              <div className="space-y-3 pt-4">
                <div className="ml-auto max-w-[75%] rounded-2xl rounded-br-md bg-orange-500 px-3.5 py-2 text-sm text-white">
                  I want a spicy biryani for two under ₹500 in Chennai
                </div>
                <div className="flex gap-2">
                  <Logo size={26} />
                  <div className="rounded-2xl rounded-bl-md bg-slate-100 px-3.5 py-2 text-sm text-slate-700">
                    Found 3 open places. Biryani House has a Chicken Dum Biryani at ₹280 — 1 star
                    rated 🔥. Shall I preview it?
                  </div>
                </div>
                <div className="ml-auto max-w-[75%] rounded-2xl rounded-br-md bg-orange-500 px-3.5 py-2 text-sm text-white">
                  Yes, show me the total
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="py-10">
          <h2 className="text-center text-2xl font-bold text-slate-900">
            Everything you need to order safely
          </h2>
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((feature) => (
              <div
                key={feature.title}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-orange-50 text-xl">
                  {feature.emoji}
                </div>
                <h3 className="mt-3 font-semibold text-slate-900">{feature.title}</h3>
                <p className="mt-1 text-sm text-slate-600">{feature.body}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="py-10">
          <h2 className="text-center text-2xl font-bold text-slate-900">How it works</h2>
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map((step, index) => (
              <div key={step.title} className="rounded-2xl bg-orange-50 p-5">
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-orange-500 text-sm font-bold text-white">
                  {index + 1}
                </span>
                <h3 className="mt-3 font-semibold text-slate-900">{step.title}</h3>
                <p className="mt-1 text-sm text-slate-600">{step.body}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="my-10 rounded-3xl bg-slate-900 px-8 py-12 text-center">
          <h2 className="text-2xl font-bold text-white">Hungry? Let the Genie handle it.</h2>
          <p className="mx-auto mt-2 max-w-xl text-slate-300">
            Create a free account and place your first AI-powered order in under a minute.
          </p>
          <div className="mt-6 flex justify-center gap-3">
            <Button size="lg" onClick={() => navigate('/signup')}>
              Start Ordering
            </Button>
          </div>
        </section>
      </main>

      <footer className="border-t border-slate-100 py-6 text-center text-sm text-slate-400">
        Twiggy Genie · AI-powered food ordering assistant
      </footer>
    </div>
  )
}
