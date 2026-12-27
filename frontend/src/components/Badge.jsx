const TONES = {
  neutral: 'bg-slate-100 text-slate-700 ring-slate-200',
  orange: 'bg-orange-100 text-orange-800 ring-orange-200',
  green: 'bg-emerald-100 text-emerald-800 ring-emerald-200',
  amber: 'bg-amber-100 text-amber-800 ring-amber-200',
  red: 'bg-rose-100 text-rose-800 ring-rose-200',
  blue: 'bg-sky-100 text-sky-800 ring-sky-200',
}

export function Badge({ tone = 'neutral', className = '', children }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]} ${className}`}
    >
      {children}
    </span>
  )
}
