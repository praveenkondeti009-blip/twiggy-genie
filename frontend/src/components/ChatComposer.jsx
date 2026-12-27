import { useRef, useState } from 'react'
import { Button } from './Button.jsx'
import { INPUT_CLASS } from '../lib/ui.js'

export function ChatComposer({ onSend, onStop, streaming, disabled = false, inputRef }) {
  const [value, setValue] = useState('')
  const internalRef = useRef(null)
  const ref = inputRef || internalRef

  const submit = () => {
    const text = value.trim()
    if (!text || streaming || disabled) return
    onSend(text)
    setValue('')
  }

  const onKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <div className="border-t border-slate-100 bg-white px-4 py-3">
      <div className="flex items-end gap-2">
        <textarea
          ref={ref}
          rows={1}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={onKeyDown}
          disabled={disabled}
          placeholder="Ask Twiggy Genie to find food, build a cart, or place an order…"
          className={`${INPUT_CLASS} tg-scroll max-h-32 min-h-[44px] resize-none py-2.5`}
        />
        {streaming ? (
          <Button variant="secondary" onClick={onStop} className="shrink-0">
            Stop
          </Button>
        ) : (
          <Button onClick={submit} disabled={disabled || !value.trim()} className="shrink-0">
            Send
          </Button>
        )}
      </div>
      <p className="mt-1.5 text-[11px] text-slate-400">
        Enter to send · Shift+Enter for a new line. The Genie never places an order without your
        explicit confirmation.
      </p>
    </div>
  )
}
