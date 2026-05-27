import { useState, useRef, KeyboardEvent } from 'react'
import { Send, Loader2 } from 'lucide-react'

interface Props {
  onSend: (text: string) => void
  loading: boolean
}

const SUGGESTIONS = [
  'Scan my C: drive',
  'Find duplicate files in Downloads',
  'What startup programs are slowing my boot?',
  'Show quarantine items',
  'List my recent scans',
]

export function ChatInput({ onSend, loading }: Props) {
  const [value, setValue] = useState('')
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  const submit = () => {
    const text = value.trim()
    if (!text || loading) return
    setValue('')
    if (textareaRef.current) textareaRef.current.style.height = 'auto'
    onSend(text)
  }

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  const onInput = () => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }

  return (
    <div className="space-y-3">
      {/* Suggestion chips */}
      <div className="flex flex-wrap gap-1.5">
        {SUGGESTIONS.map((s) => (
          <button
            key={s}
            onClick={() => { setValue(s); textareaRef.current?.focus() }}
            className="px-2.5 py-1 rounded-lg text-xs text-ink-subtle bg-white/4 border border-white/8 hover:bg-white/8 hover:text-ink transition-colors"
          >
            {s}
          </button>
        ))}
      </div>

      {/* Input row */}
      <div className="flex items-end gap-2 bg-white/4 border border-white/10 rounded-2xl px-4 py-3 focus-within:border-white/20 transition-colors">
        <textarea
          ref={textareaRef}
          rows={1}
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyDown={onKeyDown}
          onInput={onInput}
          placeholder="Ask NyxCore AI anything about your disk…"
          disabled={loading}
          className="flex-1 bg-transparent text-sm text-ink placeholder:text-ink-faint resize-none outline-none leading-relaxed disabled:opacity-50"
          style={{ minHeight: '24px', maxHeight: '160px' }}
        />
        <button
          onClick={submit}
          disabled={!value.trim() || loading}
          className="shrink-0 w-8 h-8 rounded-xl flex items-center justify-center bg-white/10 hover:bg-white/18 border border-white/15 text-white transition-colors disabled:opacity-30 disabled:cursor-not-allowed"
        >
          {loading ? (
            <Loader2 size={14} className="animate-spin" />
          ) : (
            <Send size={14} />
          )}
        </button>
      </div>

      <p className="text-[10px] text-ink-faint text-center">
        Enter to send · Shift+Enter for new line · Destructive actions require confirmation
      </p>
    </div>
  )
}
