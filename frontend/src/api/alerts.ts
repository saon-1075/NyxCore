import client from './client'

export interface DiskAlert {
  id: string
  path: string
  threshold_pct: number
  usage_pct: number
  total_bytes: number
  free_bytes: number
  triggered_at: string
  dismissed: boolean
  dismissed_at: string | null
}

export interface AlertListResponse {
  alerts: DiskAlert[]
  count: number
  active_count: number
}

export const alertsApi = {
  list: (includeDismissed = false) =>
    client
      .get<AlertListResponse>('/alerts', {
        params: { include_dismissed: includeDismissed },
      })
      .then((r) => r.data),

  dismiss: (id: string) =>
    client.patch<DiskAlert>(`/alerts/${id}/dismiss`).then((r) => r.data),

  dismissAll: () =>
    client
      .post<{ dismissed: number }>('/alerts/dismiss-all')
      .then((r) => r.data),
}
