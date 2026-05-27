import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { schedulerApi } from '@/api/scheduler'
import type { CreateJobPayload } from '@/api/scheduler'

export function useJobList() {
  return useQuery({
    queryKey: ['scheduler', 'jobs'],
    queryFn: schedulerApi.list,
    refetchInterval: 10_000,
  })
}

export function useJob(jobId: string | null) {
  return useQuery({
    queryKey: ['scheduler', 'jobs', jobId],
    queryFn: () => schedulerApi.get(jobId!),
    enabled: !!jobId,
  })
}

export function useJobHistory(jobId: string | null) {
  return useQuery({
    queryKey: ['scheduler', 'history', jobId],
    queryFn: () => schedulerApi.history(jobId!),
    enabled: !!jobId,
    refetchInterval: 5000,
  })
}

export function useCreateJob() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (p: CreateJobPayload) => schedulerApi.create(p),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['scheduler', 'jobs'] }),
  })
}

export function useTriggerJob() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (jobId: string) => schedulerApi.trigger(jobId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['scheduler'] }),
  })
}

export function usePauseJob() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ jobId, paused }: { jobId: string; paused: boolean }) =>
      schedulerApi.pause(jobId, paused),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['scheduler', 'jobs'] }),
  })
}

export function useDeleteJob() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (jobId: string) => schedulerApi.delete(jobId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['scheduler', 'jobs'] }),
  })
}
