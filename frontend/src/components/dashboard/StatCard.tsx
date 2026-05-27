import { motion } from 'framer-motion'
import { cn } from '@/lib/utils'
import { AnimatedCounter } from '@/components/ui/AnimatedCounter'

interface StatCardProps {
  title: string
  value: number
  format?: (v: number) => string
  icon: React.ReactNode
  trend?: { value: number; label: string }
  color?: 'indigo' | 'cyan' | 'crimson' | 'amber' | 'emerald'
  className?: string
}

const colorMap = {
  indigo: {
    icon: 'text-indigo-bright bg-indigo/10 border-indigo/20',
    glow: 'shadow-glow-sm',
    trend: 'text-indigo-bright',
  },
  cyan: {
    icon: 'text-cyan-bright bg-cyan/10 border-cyan/20',
    glow: 'shadow-glow-cyan',
    trend: 'text-cyan-bright',
  },
  crimson: {
    icon: 'text-crimson-bright bg-crimson/10 border-crimson/20',
    glow: 'shadow-glow-crimson',
    trend: 'text-crimson-bright',
  },
  amber: {
    icon: 'text-amber-bright bg-amber/10 border-amber/20',
    glow: 'shadow-glow-amber',
    trend: 'text-amber-bright',
  },
  emerald: {
    icon: 'text-emerald-bright bg-emerald/10 border-emerald/20',
    glow: 'shadow-glow-emerald',
    trend: 'text-emerald-bright',
  },
}

export function StatCard({
  title,
  value,
  format,
  icon,
  trend,
  color = 'indigo',
  className,
}: StatCardProps) {
  const c = colorMap[color]

  return (
    <motion.div
      className={cn('glass-card p-5', className)}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35 }}
      whileHover={{ y: -2, transition: { duration: 0.2 } }}
    >
      <div className="flex items-start justify-between mb-4">
        <div className={cn('p-2 rounded-xl border', c.icon)}>{icon}</div>
        {trend && (
          <span className={cn('text-xs font-mono', c.trend)}>
            {trend.value > 0 ? '+' : ''}{trend.value} {trend.label}
          </span>
        )}
      </div>
      <AnimatedCounter
        value={value}
        format={format}
        className="text-2xl font-display font-bold text-ink metric-number block"
      />
      <p className="text-xs text-ink-subtle mt-1">{title}</p>
    </motion.div>
  )
}
