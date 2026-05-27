import { cn } from '@/lib/utils'
import type { ScanStatus, JobStatus, RunStatus } from '@/types'

type AnyStatus = ScanStatus | JobStatus | RunStatus | 'low' | 'medium' | 'high' | 'critical' | 'quarantined' | 'restored'

const variants: Record<string, string> = {
  pending: 'bg-ink-faint/40 text-ink-muted border border-ink-faint/30',
  running: 'bg-indigo/15 text-indigo-bright border border-indigo/30',
  completed: 'bg-emerald/15 text-emerald-bright border border-emerald/30',
  failed: 'bg-crimson/15 text-crimson-bright border border-crimson/30',
  cancelled: 'bg-ink-faint/40 text-ink-muted border border-ink-faint/30',
  active: 'bg-emerald/15 text-emerald-bright border border-emerald/30',
  paused: 'bg-amber/15 text-amber-bright border border-amber/30',
  disabled: 'bg-ink-faint/40 text-ink-muted border border-ink-faint/30',
  skipped: 'bg-ink-faint/40 text-ink-muted border border-ink-faint/30',
  low: 'bg-emerald/15 text-emerald-bright border border-emerald/30',
  medium: 'bg-amber/15 text-amber-bright border border-amber/30',
  high: 'bg-crimson/15 text-crimson-bright border border-crimson/30',
  critical: 'bg-crimson/25 text-crimson-bright border border-crimson/50',
  quarantined: 'bg-amber/15 text-amber-bright border border-amber/30',
  restored: 'bg-emerald/15 text-emerald-bright border border-emerald/30',
}

const dots: Record<string, string> = {
  running: 'bg-indigo animate-pulse',
  active: 'bg-emerald animate-pulse',
  completed: 'bg-emerald',
  failed: 'bg-crimson',
  critical: 'bg-crimson animate-pulse',
  high: 'bg-crimson',
  medium: 'bg-amber',
  low: 'bg-emerald',
}

interface StatusBadgeProps {
  status: AnyStatus
  className?: string
  showDot?: boolean
}

export function StatusBadge({ status, className, showDot = true }: StatusBadgeProps) {
  const variant = variants[status] ?? variants.pending
  const dot = dots[status]

  return (
    <span
      className={cn(
        'badge text-xs font-medium capitalize',
        variant,
        className
      )}
    >
      {showDot && dot && (
        <span className={cn('inline-block w-1.5 h-1.5 rounded-full', dot)} />
      )}
      {status}
    </span>
  )
}
