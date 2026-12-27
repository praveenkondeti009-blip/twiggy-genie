import { Logo } from './Logo.jsx'

export function TypingIndicator() {
  return (
    <span className="inline-flex items-center gap-1 align-middle">
      {[0, 1, 2].map((index) => (
        <span
          key={index}
          className="tg-dot h-1.5 w-1.5 rounded-full bg-slate-400"
          style={{ animationDelay: `${index * 0.15}s` }}
        />
      ))}
    </span>
  )
}

function renderFormattedText(text) {
  const parts = String(text).split(/(\*\*[^*]+\*\*)/g)
  return parts.map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return <strong key={index}>{part.slice(2, -2)}</strong>
    }
    return part
  })
}

export function ChatBubble({ role, content, streaming = false, children }) {
  if (role === 'system') {
    return (
      <div className="my-2 flex justify-center">
        <span className="max-w-[90%] rounded-full bg-slate-100 px-3 py-1 text-center text-xs font-medium text-slate-500">
          {content}
        </span>
      </div>
    )
  }

  if (role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-orange-500 px-4 py-2.5 text-sm text-white shadow-sm">
          {content}
        </div>
      </div>
    )
  }

  return (
    <div className="flex items-start gap-2.5">
      <div className="mt-0.5 shrink-0">
        <Logo size={30} />
      </div>
      <div className="max-w-[85%] rounded-2xl rounded-bl-md bg-white px-4 py-2.5 text-sm text-slate-800 shadow-sm ring-1 ring-slate-100">
        {content ? (
          <span className="whitespace-pre-wrap">{renderFormattedText(content)}</span>
        ) : streaming ? (
          <TypingIndicator />
        ) : null}
        {children}
      </div>
    </div>
  )
}
