import { Badge } from './Badge.jsx'
import { STATUS_LABELS } from '../lib/constants.js'

const TONES = {
  placed: 'blue',
  accepted: 'orange',
  preparing: 'amber',
  out_for_delivery: 'orange',
  delivered: 'green',
  cancelled: 'red',
}

export function StatusBadge({ status, className = '' }) {
  return (
    <Badge tone={TONES[status] || 'neutral'} className={className}>
      {STATUS_LABELS[status] || status}
    </Badge>
  )
}
