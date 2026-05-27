import client from './client'

export interface ChatMessageEntry {
  role: 'user' | 'assistant'
  content: string
}

export interface PendingAction {
  action: string
  params: Record<string, unknown>
  confirmation_summary: string
}

export interface ChatResponse {
  reply: string
  action_taken: string | null
  result_data: unknown
  requires_confirmation: boolean
  pending_action: PendingAction | null
}

export const chatApi = {
  send: (message: string, history: ChatMessageEntry[]) =>
    client
      .post<ChatResponse>('/chat/message', { message, history })
      .then((r) => r.data),

  confirm: (pending_action: PendingAction) =>
    client
      .post<ChatResponse>('/chat/confirm', { pending_action })
      .then((r) => r.data),
}
