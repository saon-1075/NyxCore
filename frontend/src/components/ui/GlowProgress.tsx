import { motion } from 'framer-motion'
import { cn } from '@/lib/utils'

interface GlowProgressProps {
  value: number
  className?: string
  color?: 'indigo' | 'cyan' | 'crimson' | 'amber' | 'emerald'
  showLabel?: boolean
  size?: 'sm' | 'md' | 'lg'
}

const colorMap = {
  indigo: { bar: 'from-indigo to-violet-bright', glow: 'rgba(99,102,241,0.5)' },
  cyan: { bar: 'from-cyan to-cyan-bright', glow: 'rgba(34,211,238,0.5)' },
  crimson: { bar: 'from-crimson to-crimson-bright', glow: 'rgba(244,63,94,0.5)' },
  amber: { bar: 'from-amber to-amber-bright', glow: 'rgba(245,158,11,0.5)' },
  emerald: { bar: 'from-emerald to-emerald-bright', glow: 'rgba(16,185,129,0.5)' },
}

const sizeMap = { sm: 'h-1', md: 'h-1.5', lg: 'h-2' }

export function GlowProgress({
  value,
  className,
  color = 'indigo',
  showLabel = false,
  size = 'md',
}: GlowProgressProps) {
  const { bar, glow } = colorMap[color]
  const pct = Math.min(100, Math.max(0, value))

  return (
    <div className={cn('w-full', className)}>
      {showLabel && (
        <div className="flex justify-between mb-1">
          <span className="text-xs text-ink-subtle">Progress</span>
          <span className="text-xs font-mono text-ink-muted">{pct.toFixed(0)}%</span>
        </div>
      )}
      <div className={cn('w-full rounded-full bg-surface-raised overflow-hidden', sizeMap[size])}>
        <motion.div
          className={cn('h-full rounded-full bg-gradient-to-r', bar)}
          initial={{ width: 0 }}
          animate={{ width: `${pct}%` }}
          transition={{ duration: 0.5, ease: 'easeOut' }}
          style={{ boxShadow: `0 0 8px ${glow}` }}
        />
      </div>
    </div>
  )
}
