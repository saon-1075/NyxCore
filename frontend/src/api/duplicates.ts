import client from './client'
import type { DuplicateScanResult } from '@/types'

export const duplicatesApi = {
  start: (rootPath: string, minSizeMb = 1) =>
    client
      .post<{ scan_id: string }>('/duplicates/scan', { root_path: rootPath, min_size_mb: minSizeMb })
      .then((r) => r.data),

  get: (scanId: string) =>
    client.get<DuplicateScanResult>(`/duplicates/results/${scanId}`).then((r) => r.data),
}
