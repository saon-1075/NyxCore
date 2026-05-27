import { useState, useCallback } from 'react'
import { chatApi, ChatMessageEntry, PendingAction } from '@/api/chat'

export type MessageRole = 'user' | 'assistant' | 'system'

export interface ChatBubble {
  id: string
  role: MessageRole
  content: string
  actionTaken?: string | null
  pendingAction?: PendingAction | null
  isConfirmation?: boolean
  isError?: boolean
}

let _id = 0
const nextId = () => String(++_id)

export function useChat() {
  const [messages, setMessages] = useState<ChatBubble[]>([
    {
      id: nextId(),
      role: 'assistant',
      content:
        "Hello! I'm the NyxCore AI. You can ask me to scan directories, find duplicates, manage quarantine, inspect startup programs, and more. What would you like to do?",
    },
  ])
  const [loading, setLoading] = useState(false)

  const _push = useCallback((bubble: ChatBubble) => {
    setMessages((prev) => [...prev, bubble])
  }, [])

  // Build history for the API from the last N message pairs
  const _buildHistory = useCallback(
    (msgs: ChatBubble[]): ChatMessageEntry[] =>
      msgs
        .filter((m) => m.role === 'user' || m.role === 'assistant')
        .filter((m) => !m.isConfirmation)
        .slice(-20)
        .map((m) => ({ role: m.role as 'user' | 'assistant', content: m.content })),
    []
  )

  const send = useCallback(
    async (text: string) => {
      const userBubble: ChatBubble = { id: nextId(), role: 'user', content: text }
      setMessages((prev) => {
        const next = [...prev, userBubble]

        // Async call inside the updater isn't ideal; we capture history here
        // and fire the API call after state is committed (see effect below).
        return next
      })
      setLoading(true)

      try {
        // Build history from current messages + new user message
        setMessages((prev) => {
          const history = _buildHistory(prev.slice(0, -1)) // exclude just-added user bubble
          // Fire API call (side effect from state update — we need to do it differently)
          return prev
        })

        // Get current messages synchronously via a ref-free approach:
        // We re-read from the state by capturing it before the push.
        const historySnapshot = _buildHistory(
          messages.filter((m) => m.role === 'user' || m.role === 'assistant').slice(-20)
        )

        const res = await chatApi.send(text, historySnapshot)

        if (res.requires_confirmation && res.pending_action) {
          _push({
            id: nextId(),
            role: 'assistant',
            content: res.reply,
            pendingAction: res.pending_action,
            isConfirmation: true,
          })
        } else {
          _push({
            id: nextId(),
            role: 'assistant',
            content: res.reply,
            actionTaken: res.action_taken,
          })
        }
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : 'Something went wrong.'
        _push({ id: nextId(), role: 'assistant', content: msg, isError: true })
      } finally {
        setLoading(false)
      }
    },
    [messages, _push, _buildHistory]
  )

  const confirm = useCallback(
    async (pendingAction: PendingAction, sourceBubbleId: string) => {
      // Replace the confirmation bubble with a "confirming..." state
      setMessages((prev) =>
        prev.map((m) =>
          m.id === sourceBubbleId ? { ...m, isConfirmation: false, pendingAction: null } : m
        )
      )
      setLoading(true)

      try {
        const res = await chatApi.confirm(pendingAction)
        _push({
          id: nextId(),
          role: 'assistant',
          content: res.reply,
          actionTaken: res.action_taken,
        })
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : 'Action failed.'
        _push({ id: nextId(), role: 'assistant', content: msg, isError: true })
      } finally {
        setLoading(false)
      }
    },
    [_push]
  )

  const cancel = useCallback((sourceBubbleId: string) => {
    setMessages((prev) =>
      prev.map((m) =>
        m.id === sourceBubbleId
          ? { ...m, content: 'Action cancelled.', isConfirmation: false, pendingAction: null }
          : m
      )
    )
  }, [])

  return { messages, loading, send, confirm, cancel }
}
