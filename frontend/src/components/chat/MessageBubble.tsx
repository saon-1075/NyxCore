import { motion } from 'framer-motion'
import { Bot, User, AlertTriangle, Zap } from 'lucide-react'
import { cn } from '@/lib/utils'
import type { ChatBubble } from '@/hooks/useChat'
import { ConfirmationCard } from './ConfirmationCard'
import type { PendingAction } from '@/api/chat'

interface Props {
  bubble: ChatBubble
  onConfirm: (action: PendingAction, id: string) => void
  onCancel: (id: string) => void
}

export function MessageBubble({ bubble, onConfirm, onCancel }: Props) {
  const isUser = bubble.role === 'user'

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18 }}
      className={cn('flex gap-3 items-start', isUser && 'flex-row-reverse')}
    >
      {/* Avatar */}
      <div
        className={cn(
          'w-7 h-7 rounded-lg flex items-center justify-center shrink-0 mt-0.5',
          isUser
            ? 'bg-white/10 border border-white/15'
            : bubble.isError
            ? 'bg-crimson/10 border border-crimson/20'
            : 'bg-white/6 border border-white/10'
        )}
      >
        {isUser ? (
          <User size={13} className="text-white/70" />
        ) : bubble.isError ? (
          <AlertTriangle size={13} className="text-crimson" />
        ) : (
          <Bot size={13} className="text-white/60" />
        )}
      </div>

      {/* Content */}
      <div className={cn('flex flex-col gap-1.5 max-w-[78%]', isUser && 'items-end')}>
        {bubble.actionTaken && (
          <span className="flex items-center gap-1.5 text-[10px] text-ink-faint font-mono uppercase tracking-wider">
            <Zap size={9} />
            {bubble.actionTaken.replace(/_/g, ' ')}
          </span>
        )}

        <div
          className={cn(
            'px-4 py-3 rounded-2xl text-sm leading-relaxed',
            isUser
              ? 'bg-white/10 border border-white/12 text-white rounded-tr-sm'
              : bubble.isError
              ? 'bg-crimson/8 border border-crimson/15 text-crimson-bright rounded-tl-sm'
              : 'bg-white/5 border border-white/8 text-ink-muted rounded-tl-sm'
          )}
        >
          <FormattedText text={bubble.content} />
        </div>

        {bubble.isConfirmation && bubble.pendingAction && (
          <ConfirmationCard
            action={bubble.pendingAction}
            onConfirm={() => onConfirm(bubble.pendingAction!, bubble.id)}
            onCancel={() => onCancel(bubble.id)}
          />
        )}
      </div>
    </motion.div>
  )
}

function FormattedText({ text }: { text: string }) {
  // Split on code spans (`...`) for inline mono formatting
  const parts = text.split(/(`[^`]+`)/g)
  return (
    <>
      {parts.map((part, i) =>
        part.startsWith('`') && part.endsWith('`') ? (
          <code
            key={i}
            className="font-mono text-xs bg-white/8 border border-white/10 rounded px-1.5 py-0.5 text-white/80"
          >
            {part.slice(1, -1)}
          </code>
        ) : (
          <span key={i}>{part}</span>
        )
      )}
    </>
  )
}
