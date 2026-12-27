export function EmptyState({ emoji = '🍽️', title, description, action, className = '' }) {
  return (
    <div className={`flex flex-col items-center justify-center px-6 py-10 text-center ${className}`}>
      <div className="mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-orange-50 text-2xl">
        {emoji}
      </div>
      {title && <h3 className="text-base font-semibold text-slate-800">{title}</h3>}
      {description && <p className="mt-1 max-w-sm text-sm text-slate-500">{description}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
