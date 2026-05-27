import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { quarantineApi } from '@/api/quarantine'

export function useQuarantineList() {
  return useQuery({
    queryKey: ['quarantine'],
    queryFn: quarantineApi.list,
  })
}

export function useQuarantineFile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (filePath: string) => quarantineApi.quarantine(filePath),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['quarantine'] })
      qc.invalidateQueries({ queryKey: ['scans'] })
    },
  })
}

export function useRestoreFile() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (qId: string) => quarantineApi.restore(qId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['quarantine'] }),
  })
}

export function useDeleteQuarantined() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (qId: string) => quarantineApi.delete(qId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['quarantine'] }),
  })
}
