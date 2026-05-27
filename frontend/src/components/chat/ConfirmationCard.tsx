import { motion } from 'framer-motion'
import { ShieldAlert, Check, X } from 'lucide-react'
import type { PendingAction } from '@/api/chat'

interface Props {
  action: PendingAction
  onConfirm: () => void
  onCancel: () => void
}

const DESTRUCTIVE_ACTIONS = new Set([
  'quarantine_file',
  'quarantine_purge',
  'scheduler_delete',
  'scan_cancel',
])

export function ConfirmationCard({ action, onConfirm, onCancel }: Props) {
  const isDestructive = DESTRUCTIVE_ACTIONS.has(action.action)

  return (
    <motion.div
      initial={{ opacity: 0, scale: 0.97 }}
      animate={{ opacity: 1, scale: 1 }}
      transition={{ duration: 0.15 }}
      className="w-full mt-1 rounded-xl border border-amber/25 bg-amber/5 overflow-hidden"
    >
      {/* Header */}
      <div className="flex items-center gap-2 px-4 py-2.5 border-b border-amber/15">
        <ShieldAlert size={13} className="text-amber shrink-0" />
        <span className="text-xs font-medium text-amber uppercase tracking-wider">
          Confirm Action
        </span>
        <span className="ml-auto font-mono text-[10px] text-ink-faint uppercase tracking-widest">
          {action.action.replace(/_/g, ' ')}
        </span>
      </div>

      {/* Summary */}
      <p className="px-4 py-3 text-sm text-ink-muted leading-relaxed">
        {action.confirmation_summary}
      </p>

      {isDestructive && (
        <p className="px-4 pb-2 text-xs text-amber/70">
          This action may be irreversible.
        </p>
      )}

      {/* Buttons */}
      <div className="flex gap-2 px-4 pb-3">
        <button
          onClick={onConfirm}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-white/10 hover:bg-white/18 border border-white/15 text-white transition-colors"
        >
          <Check size={11} />
          Confirm
        </button>
        <button
          onClick={onCancel}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-transparent hover:bg-white/5 border border-white/10 text-ink-subtle transition-colors"
        >
          <X size={11} />
          Cancel
        </button>
      </div>
    </motion.div>
  )
}
