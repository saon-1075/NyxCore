import client from './client'
import type { QuarantineEntry } from '@/types'

// ── Backend shape ─────────────────────────────────────────────────────────────

interface BackendQuarantineItem {
  id: string
  original_path: string
  original_size_bytes: number
  original_mtime: string
  quarantined_at: string
  risk_score: number | null   // int 0-100
  status: string
  restored_at?: string
  purged_at?: string
}

// ── Adapter ───────────────────────────────────────────────────────────────────

function adapt(item: BackendQuarantineItem): QuarantineEntry {
  return {
    quarantine_id: item.id,
    original_path: item.original_path,
    quarantined_at: item.quarantined_at,
    size_bytes:     item.original_size_bytes,
    risk_score:     (item.risk_score ?? 0) / 100,
    risk_flags:     [],
    status: item.status as QuarantineEntry['status'],
  }
}

// ── API calls ─────────────────────────────────────────────────────────────────

export const quarantineApi = {
  list: () =>
    client
      .get<{ items: BackendQuarantineItem[] }>('/quarantine')
      .then((r) => r.data.items.map(adapt)),

  quarantine: (filePath: string) =>
    client
      .post<BackendQuarantineItem>('/quarantine', { path: filePath, reason: 'manual' })
      .then((r) => adapt(r.data)),

  restore: (quarantineId: string) =>
    client
      .post<BackendQuarantineItem>(`/quarantine/${quarantineId}/restore`, {})
      .then((r) => adapt(r.data)),

  // Backend requires a purge confirmation token equal to the item id
  delete: (quarantineId: string) =>
    client
      .post(`/quarantine/${quarantineId}/purge`, {
        confirm_token: quarantineId,
        reason: 'user_purge',
      })
      .then((r) => r.data),
}
