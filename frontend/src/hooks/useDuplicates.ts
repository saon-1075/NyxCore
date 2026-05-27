import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { duplicatesApi } from '@/api/duplicates'
import type { DuplicateScanResult } from '@/types'

export function useDuplicateScan(scanId: string | null) {
  return useQuery({
    queryKey: ['duplicates', scanId],
    queryFn: () => duplicatesApi.get(scanId!),
    enabled: !!scanId,
    refetchInterval: (query) => {
      const data = query.state.data as DuplicateScanResult | undefined
      const isActive = data?.status === 'running' || data?.status === 'pending'
      return isActive ? 1500 : false
    },
  })
}

export function useStartDuplicateScan() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ rootPath, minSizeMb }: { rootPath: string; minSizeMb?: number }) =>
      duplicatesApi.start(rootPath, minSizeMb),
    onSuccess: () =>
      qc.invalidateQueries({ queryKey: ['duplicates'] }),
  })
}
