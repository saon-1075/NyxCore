import { motion } from 'framer-motion'
import { cn } from '@/lib/utils'

interface GlowCardProps {
  children: React.ReactNode
  className?: string
  hover?: boolean
  glow?: 'indigo' | 'cyan' | 'crimson' | 'amber' | 'emerald' | 'none'
  onClick?: () => void
}

const glowMap = {
  indigo: 'hover:shadow-glow-sm hover:border-indigo/30',
  cyan: 'hover:shadow-glow-cyan hover:border-cyan/30',
  crimson: 'hover:shadow-glow-crimson hover:border-crimson/30',
  amber: 'hover:shadow-glow-amber hover:border-amber/30',
  emerald: 'hover:shadow-glow-emerald hover:border-emerald/30',
  none: '',
}

export function GlowCard({
  children,
  className,
  hover = false,
  glow = 'indigo',
  onClick,
}: GlowCardProps) {
  return (
    <motion.div
      className={cn(
        'glass-card',
        hover && ['transition-all duration-300 cursor-pointer hover:-translate-y-0.5', glowMap[glow]],
        className
      )}
      onClick={onClick}
      whileTap={onClick ? { scale: 0.99 } : undefined}
    >
      {children}
    </motion.div>
  )
}
