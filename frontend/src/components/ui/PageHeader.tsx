import { motion } from 'framer-motion'
import { cn } from '@/lib/utils'

interface PageHeaderProps {
  title: string
  subtitle?: string
  icon?: React.ReactNode
  actions?: React.ReactNode
  className?: string
}

export function PageHeader({ title, subtitle, icon, actions, className }: PageHeaderProps) {
  return (
    <motion.div
      className={cn('flex items-start justify-between mb-6', className)}
      initial={{ opacity: 0, y: -8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
    >
      <div className="flex items-center gap-3">
        {icon && (
          <div className="p-2 rounded-xl bg-indigo/10 border border-indigo/20 text-indigo-bright">
            {icon}
          </div>
        )}
        <div>
          <h1 className="text-xl font-display font-semibold text-ink tracking-tight">{title}</h1>
          {subtitle && <p className="text-sm text-ink-subtle mt-0.5">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </motion.div>
  )
}
