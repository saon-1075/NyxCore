import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { alertsApi } from '@/api/alerts'

const ALERTS_KEY = ['alerts']

export function useAlerts() {
  return useQuery({
    queryKey: ALERTS_KEY,
    queryFn: () => alertsApi.list(false),
    refetchInterval: 30_000,
    staleTime: 10_000,
  })
}

export function useDismissAlert() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => alertsApi.dismiss(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ALERTS_KEY }),
  })
}

export function useDismissAllAlerts() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => alertsApi.dismissAll(),
    onSuccess: () => qc.invalidateQueries({ queryKey: ALERTS_KEY }),
  })
}
