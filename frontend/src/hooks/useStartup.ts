import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { startupApi } from '@/api/startup'

export function useStartupResults() {
  return useQuery({
    queryKey: ['startup', 'results'],
    queryFn: startupApi.results,
    staleTime: 60_000,
    retry: false,
  })
}

export function useStartupAnalyze() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: startupApi.analyze,
    onSuccess: (data) => {
      qc.setQueryData(['startup', 'results'], data)
    },
  })
}

export function useStartupHeavy() {
  return useQuery({
    queryKey: ['startup', 'heavy'],
    queryFn: () => startupApi.heavy(),
    staleTime: 60_000,
    retry: false,
  })
}

export function useStartupSuspicious() {
  return useQuery({
    queryKey: ['startup', 'suspicious'],
    queryFn: () => startupApi.suspicious(),
    staleTime: 60_000,
    retry: false,
  })
}
