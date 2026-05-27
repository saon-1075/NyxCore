import { useEffect, useRef } from 'react'
import { motion } from 'framer-motion'
import { Bot, Sparkles } from 'lucide-react'
import { useChat } from '@/hooks/useChat'
import { MessageBubble } from '@/components/chat/MessageBubble'
import { ChatInput } from '@/components/chat/ChatInput'
import type { PendingAction } from '@/api/chat'

export default function ChatPage() {
  const { messages, loading, send, confirm, cancel } = useChat()
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  return (
    <div className="flex flex-col h-full max-h-[calc(100vh-2rem)]">
      {/* Header */}
      <div className="shrink-0 flex items-center gap-3 pb-5 border-b border-white/6">
        <div className="w-9 h-9 rounded-xl bg-white/6 border border-white/10 flex items-center justify-center">
          <Bot size={17} className="text-white/70" />
        </div>
        <div>
          <h1 className="text-lg font-display font-semibold text-ink tracking-wide">
            NyxCore AI
          </h1>
          <p className="text-xs text-ink-subtle">
            Natural language disk management
          </p>
        </div>
        <div className="ml-auto flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald/8 border border-emerald/15">
          <span className="w-1.5 h-1.5 rounded-full bg-emerald animate-pulse" />
          <span className="text-[10px] text-emerald font-medium uppercase tracking-wider">
            Online
          </span>
        </div>
      </div>

      {/* Capability pills */}
      <div className="shrink-0 flex flex-wrap gap-1.5 py-3 border-b border-white/4">
        {CAPABILITIES.map((c) => (
          <span
            key={c}
            className="px-2 py-0.5 rounded-full text-[10px] font-medium text-ink-subtle bg-white/4 border border-white/6 uppercase tracking-wider"
          >
            {c}
          </span>
        ))}
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto scrollbar-thin py-5 space-y-5">
        {messages.map((bubble) => (
          <MessageBubble
            key={bubble.id}
            bubble={bubble}
            onConfirm={(action: PendingAction, id: string) => confirm(action, id)}
            onCancel={(id: string) => cancel(id)}
          />
        ))}

        {loading && <TypingIndicator />}
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="shrink-0 pt-4 border-t border-white/6">
        <ChatInput onSend={send} loading={loading} />
      </div>
    </div>
  )
}

function TypingIndicator() {
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      className="flex gap-3 items-center"
    >
      <div className="w-7 h-7 rounded-lg bg-white/6 border border-white/10 flex items-center justify-center shrink-0">
        <Sparkles size={12} className="text-white/50 animate-pulse" />
      </div>
      <div className="flex gap-1 px-4 py-3 rounded-2xl rounded-tl-sm bg-white/5 border border-white/8">
        {[0, 1, 2].map((i) => (
          <motion.span
            key={i}
            className="w-1.5 h-1.5 rounded-full bg-white/30"
            animate={{ opacity: [0.3, 1, 0.3] }}
            transition={{ duration: 1.2, repeat: Infinity, delay: i * 0.2 }}
          />
        ))}
      </div>
    </motion.div>
  )
}

const CAPABILITIES = [
  'Scan & Analyze',
  'Find Duplicates',
  'Quarantine',
  'Startup Programs',
  'Scheduler',
  'Disk Alerts',
]
