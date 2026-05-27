import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { scansApi } from '@/api/scans'
import type { ScanRequest, ScanResult } from '@/types'

export function useScanList() {
  return useQuery({
    queryKey: ['scans'],
    queryFn: scansApi.list,
    refetchInterval: (query) => {
      const data = query.state.data as ScanResult[] | undefined
      if (data?.some((s) => s.status === 'running')) return 800
      if (data?.some((s) => s.status === 'pending')) return 1500
      return false
    },
  })
}

export function useScan(scanId: string | null) {
  return useQuery({
    queryKey: ['scans', scanId],
    queryFn: () => scansApi.get(scanId!),
    enabled: !!scanId,
    refetchInterval: (query) => {
      const data = query.state.data as ScanResult | undefined
      if (data?.status === 'running') return 800
      if (data?.status === 'pending') return 1500
      return false
    },
  })
}

export function useStartScan() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (req: ScanRequest) => scansApi.start(req),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['scans'] }),
  })
}

export function useCancelScan() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (scanId: string) => scansApi.cancel(scanId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['scans'] }),
  })
}
