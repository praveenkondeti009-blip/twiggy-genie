const VEG_LABELS = {
  veg: 'Veg',
  jain: 'Jain veg',
  egg: 'Contains egg',
  eggetarian: 'Eggetarian',
  nonveg: 'Non-veg',
}

export function VegBadge({ vegType }) {
  const value = (vegType || '').toLowerCase()
  const isVeg = value === 'veg' || value === 'jain'
  const isEgg = value === 'egg' || value === 'eggetarian'
  const border = isVeg ? 'border-emerald-600' : isEgg ? 'border-amber-500' : 'border-rose-600'
  const dot = isVeg ? 'bg-emerald-600' : isEgg ? 'bg-amber-500' : 'bg-rose-600'
  const label = VEG_LABELS[value] || value || 'Veg'
  return (
    <span className="inline-flex items-center gap-1" title={label}>
      <span
        className={`inline-flex h-4 w-4 items-center justify-center rounded-[4px] border ${border}`}
      >
        <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      </span>
      <span className="text-xs font-medium text-slate-600">{label}</span>
    </span>
  )
}

export function SpiceDots({ level = 0, className = '' }) {
  const count = Math.max(0, Math.min(5, Number(level) || 0))
  return (
    <span
      className={`inline-flex items-center gap-0.5 ${className}`}
      title={`Spice level ${count}/5`}
    >
      {[0, 1, 2, 3, 4].map((index) => (
        <span
          key={index}
          className={`h-1.5 w-1.5 rounded-full ${index < count ? 'bg-orange-500' : 'bg-slate-200'}`}
        />
      ))}
    </span>
  )
}
