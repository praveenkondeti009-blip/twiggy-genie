export function Logo({ size = 36, withWord = false, className = '' }) {
  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <span
        className="relative inline-flex items-center justify-center rounded-2xl bg-gradient-to-br from-orange-400 to-amber-500 text-white shadow-sm"
        style={{ width: size, height: size }}
      >
        <svg
          viewBox="0 0 24 24"
          width={size * 0.62}
          height={size * 0.62}
          fill="none"
          aria-hidden="true"
        >
          <path
            d="M12 2.6c3.1 3.6 5.2 6.4 5.2 9.4A5.2 5.2 0 0 1 6.8 12c0-3 2.1-5.8 5.2-9.4Z"
            fill="currentColor"
          />
          <path
            d="M12 8.2V21"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            opacity="0.85"
          />
          <path
            d="M12 15.2c1.9 0 3.4-1.2 4.3-2.9"
            stroke="currentColor"
            strokeWidth="1.4"
            strokeLinecap="round"
            opacity="0.7"
          />
        </svg>
      </span>
      {withWord && (
        <span className="text-lg font-extrabold tracking-tight text-slate-900">
          Twiggy <span className="text-orange-500">Genie</span>
        </span>
      )}
    </span>
  )
}
