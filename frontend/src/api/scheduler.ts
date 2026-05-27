import client from './client'
import type {
  ScheduledJob,
  RunHistoryEntry,
  ScheduleConfig,
  TaskConfig,
  TaskType,
  ScheduleType,
} from '@/types'

export interface CreateJobPayload {
  name: string
  task_type: TaskType
  schedule_type: ScheduleType
  schedule_config: ScheduleConfig
  task_config: TaskConfig
}

export const schedulerApi = {
  create: (payload: CreateJobPayload) =>
    client.post<ScheduledJob>('/scheduler/create', payload).then((r) => r.data),

  list: () =>
    client.get<{ jobs: ScheduledJob[] }>('/scheduler/jobs').then((r) => r.data.jobs),

  get: (jobId: string) =>
    client.get<ScheduledJob>(`/scheduler/jobs/${jobId}`).then((r) => r.data),

  trigger: (jobId: string) =>
    client.post(`/scheduler/jobs/${jobId}/run`).then((r) => r.data),

  pause: (jobId: string, paused: boolean) =>
    client.patch(`/scheduler/jobs/${jobId}/pause`, { paused }).then((r) => r.data),

  delete: (jobId: string) =>
    client.delete(`/scheduler/jobs/${jobId}`).then((r) => r.data),

  history: (jobId: string) =>
    client.get<RunHistoryEntry[]>(`/scheduler/jobs/${jobId}/history`).then((r) => r.data),
}
