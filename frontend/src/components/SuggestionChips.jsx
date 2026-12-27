import { CHIP_CLASS } from '../lib/ui.js'

export function SuggestionChips({ suggestions = [], onPick, className = '' }) {
  return (
    <div className={`flex flex-wrap gap-2 ${className}`}>
      {suggestions.map((suggestion) => (
        <button key={suggestion} type="button" onClick={() => onPick(suggestion)} className={CHIP_CLASS}>
          {suggestion}
        </button>
      ))}
    </div>
  )
}
