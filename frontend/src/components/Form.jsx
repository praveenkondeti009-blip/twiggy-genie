import { INPUT_CLASS, SELECT_CLASS } from '../lib/ui.js'

export function FormField({ label, htmlFor, hint, error, children, className = '' }) {
  return (
    <div className={className}>
      {label && (
        <label className="mb-1 block text-sm font-medium text-slate-700" htmlFor={htmlFor}>
          {label}
        </label>
      )}
      {children}
      {error ? (
        <p className="mt-1 text-xs font-medium text-rose-600">{error}</p>
      ) : hint ? (
        <p className="mt-1 text-xs text-slate-400">{hint}</p>
      ) : null}
    </div>
  )
}

export function TextInput({ id, error = false, className = '', ...rest }) {
  return (
    <input
      id={id}
      className={`${INPUT_CLASS} ${error ? 'border-rose-300 focus:border-rose-400 focus:ring-rose-100' : ''} ${className}`}
      {...rest}
    />
  )
}

export function Select({ id, error = false, className = '', children, ...rest }) {
  return (
    <select
      id={id}
      className={`${SELECT_CLASS} ${error ? 'border-rose-300 focus:border-rose-400 focus:ring-rose-100' : ''} ${className}`}
      {...rest}
    >
      {children}
    </select>
  )
}

export function TextArea({ id, error = false, className = '', ...rest }) {
  return (
    <textarea
      id={id}
      className={`${INPUT_CLASS} ${error ? 'border-rose-300 focus:border-rose-400 focus:ring-rose-100' : ''} ${className}`}
      {...rest}
    />
  )
}

export function ErrorAlert({ children, className = '' }) {
  if (!children) return null
  return (
    <div
      role="alert"
      className={`rounded-xl bg-rose-50 px-3 py-2 text-sm font-medium text-rose-700 ring-1 ring-inset ring-rose-200 ${className}`}
    >
      {children}
    </div>
  )
}
