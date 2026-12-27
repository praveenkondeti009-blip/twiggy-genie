import { useEffect } from 'react'

const SIDE_CLASS = {
  left: 'left-0',
  right: 'right-0',
}

const OFFSET_CLASS = {
  left: '-translate-x-full',
  right: 'translate-x-full',
}

export function Drawer({ open, onClose, title, side = 'left', widthClass = 'w-80', children }) {
  useEffect(() => {
    if (!open) return undefined
    const onKey = (event) => {
      if (event.key === 'Escape') onClose?.()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  return (
    <div className={`fixed inset-0 z-50 ${open ? '' : 'pointer-events-none'}`}>
      <button
        type="button"
        aria-label="Close panel"
        tabIndex={open ? 0 : -1}
        className={`absolute inset-0 bg-slate-900/40 backdrop-blur-sm transition-opacity ${
          open ? 'opacity-100' : 'opacity-0'
        }`}
        onClick={onClose}
      />
      <aside
        className={`absolute top-0 ${SIDE_CLASS[side]} flex h-full max-w-[85%] ${widthClass} flex-col bg-white shadow-2xl transition-transform duration-200 ${
          open ? 'translate-x-0' : OFFSET_CLASS[side]
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
          <span className="text-sm font-bold text-slate-900">{title}</span>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
            aria-label="Close"
          >
            <svg className="h-5 w-5" viewBox="0 0 20 20" fill="none" aria-hidden="true">
              <path
                d="M5 5l10 10M15 5L5 15"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinecap="round"
              />
            </svg>
          </button>
        </div>
        <div className="tg-scroll flex-1 overflow-y-auto">{children}</div>
      </aside>
    </div>
  )
}
