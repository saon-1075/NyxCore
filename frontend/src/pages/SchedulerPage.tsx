import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Clock, Play, Pause, Trash2, Plus, X, Check } from 'lucide-react'
import { PageHeader } from '@/components/ui/PageHeader'
import { GlowCard } from '@/components/ui/GlowCard'
import { StatusBadge } from '@/components/ui/StatusBadge'
import {
  useJobList,
  useCreateJob,
  useTriggerJob,
  usePauseJob,
  useDeleteJob,
  useJobHistory,
} from '@/hooks/useScheduler'
import { formatRelative } from '@/lib/formatters'
import type { ScheduledJob, ScheduleType, TaskType } from '@/types'
import type { CreateJobPayload } from '@/api/scheduler'

function JobCard({ job }: { job: ScheduledJob }) {
  const trigger = useTriggerJob()
  const pause = usePauseJob()
  const del = useDeleteJob()
  const [showHistory, setShowHistory] = useState(false)
  const { data: history } = useJobHistory(showHistory ? job.id : null)

  const rootPath = (job.task_config.root as string | undefined) ?? ''

  return (
    <GlowCard className="p-4">
      <div className="flex items-start justify-between mb-3">
        <div>
          <p className="text-sm font-medium text-ink">{job.name}</p>
          {rootPath && <p className="text-xs font-mono text-ink-subtle mt-0.5">{rootPath}</p>}
        </div>
        <StatusBadge status={job.status} />
      </div>

      <div className="flex gap-4 text-xs font-mono text-ink-subtle mb-3">
        <span className="capitalize">{job.schedule_type}</span>
        {job.next_run && <span>Next: <span className="text-cyan-bright">{formatRelative(job.next_run)}</span></span>}
        {job.last_run && <span>Last: <span className="text-ink-muted">{formatRelative(job.last_run)}</span></span>}
      </div>

      <div className="flex gap-2">
        <button
          onClick={() => trigger.mutate(job.id)}
          className="flex items-center gap-1 text-xs text-indigo-bright hover:text-indigo transition-colors"
        >
          <Play size={11} /> Run now
        </button>
        <button
          onClick={() => pause.mutate({ jobId: job.id, paused: job.status === 'active' })}
          className="flex items-center gap-1 text-xs text-amber-bright hover:text-amber transition-colors"
        >
          <Pause size={11} /> {job.status === 'paused' ? 'Resume' : 'Pause'}
        </button>
        <button
          onClick={() => setShowHistory(!showHistory)}
          className="flex items-center gap-1 text-xs text-ink-subtle hover:text-ink transition-colors"
        >
          <Clock size={11} /> History
        </button>
        <button
          onClick={() => del.mutate(job.id)}
          className="flex items-center gap-1 text-xs text-crimson-bright hover:text-crimson transition-colors ml-auto"
        >
          <Trash2 size={11} />
        </button>
      </div>

      <AnimatePresence>
        {showHistory && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden"
          >
            <div className="mt-3 pt-3 border-t border-indigo/8 space-y-1.5 max-h-40 overflow-y-auto scrollbar-thin">
              {!history?.length && (
                <p className="text-xs text-ink-subtle">No history yet</p>
              )}
              {history?.map((r) => (
                <div key={r.id} className="flex items-center gap-3 text-xs">
                  <StatusBadge status={r.status} showDot={false} className="text-[10px] px-1.5 py-0.5" />
                  <span className="font-mono text-ink-subtle">{formatRelative(r.started_at)}</span>
                  <span className="text-ink-faint">{r.triggered_by}</span>
                  {r.error && <span className="text-crimson-bright truncate">{r.error}</span>}
                </div>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </GlowCard>
  )
}

function CreateJobPanel({ onClose }: { onClose: () => void }) {
  const [name, setName] = useState('')
  const [rootPath, setRootPath] = useState('C:\\')
  const [taskType, setTaskType] = useState<TaskType>('scan')
  const [scheduleType, setScheduleType] = useState<ScheduleType>('interval')
  const [intervalMin, setIntervalMin] = useState(60)
  const [hour, setHour] = useState(2)
  const createJob = useCreateJob()

  const handleSubmit = async () => {
    const payload: CreateJobPayload = {
      name,
      task_type: taskType,
      schedule_type: scheduleType,
      task_config: { root: rootPath },
      schedule_config:
        scheduleType === 'interval'
          ? { minutes: intervalMin }
          : { hour, minute: 0 },
    }
    await createJob.mutateAsync(payload)
    onClose()
  }

  return (
    <GlowCard className="p-5 mb-4">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-display font-semibold text-ink">New Scheduled Job</h3>
        <button onClick={onClose} className="text-ink-subtle hover:text-ink">
          <X size={14} />
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3 mb-4">
        <div>
          <label className="section-label mb-1 block">Name</label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="w-full bg-surface-raised border border-indigo/15 rounded-lg px-3 py-2 text-sm text-ink focus:outline-none focus:border-indigo/40"
            placeholder="Daily scan"
          />
        </div>
        <div>
          <label className="section-label mb-1 block">Root Path</label>
          <input
            value={rootPath}
            onChange={(e) => setRootPath(e.target.value)}
            className="w-full bg-surface-raised border border-indigo/15 rounded-lg px-3 py-2 text-sm font-mono text-ink focus:outline-none focus:border-indigo/40"
          />
        </div>
        <div>
          <label className="section-label mb-1 block">Task Type</label>
          <select
            value={taskType}
            onChange={(e) => setTaskType(e.target.value as TaskType)}
            className="w-full bg-surface-raised border border-indigo/15 rounded-lg px-3 py-2 text-sm text-ink focus:outline-none"
          >
            <option value="scan">File Scan</option>
            <option value="duplicate_scan">Duplicate Scan</option>
          </select>
        </div>
        <div>
          <label className="section-label mb-1 block">Schedule</label>
          <select
            value={scheduleType}
            onChange={(e) => setScheduleType(e.target.value as ScheduleType)}
            className="w-full bg-surface-raised border border-indigo/15 rounded-lg px-3 py-2 text-sm text-ink focus:outline-none"
          >
            <option value="interval">Interval</option>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
          </select>
        </div>

        {scheduleType === 'interval' && (
          <div>
            <label className="section-label mb-1 block">Interval (minutes)</label>
            <input
              type="number"
              value={intervalMin}
              onChange={(e) => setIntervalMin(Number(e.target.value))}
              className="w-full bg-surface-raised border border-indigo/15 rounded-lg px-3 py-2 text-sm text-ink focus:outline-none"
              min={1}
            />
          </div>
        )}

        {(scheduleType === 'daily' || scheduleType === 'weekly') && (
          <div>
            <label className="section-label mb-1 block">Hour (0–23)</label>
            <input
              type="number"
              value={hour}
              onChange={(e) => setHour(Number(e.target.value))}
              className="w-full bg-surface-raised border border-indigo/15 rounded-lg px-3 py-2 text-sm text-ink focus:outline-none"
              min={0}
              max={23}
            />
          </div>
        )}
      </div>

      <button
        onClick={handleSubmit}
        disabled={!name || createJob.isPending}
        className="flex items-center gap-2 px-4 py-2 rounded-xl bg-indigo/15 hover:bg-indigo/25 border border-indigo/30 text-indigo-bright text-sm font-medium transition-all disabled:opacity-50"
      >
        <Check size={13} /> Create Job
      </button>
    </GlowCard>
  )
}

export default function SchedulerPage() {
  const { data: jobs, isLoading } = useJobList()
  const [showCreate, setShowCreate] = useState(false)

  return (
    <div>
      <PageHeader
        title="Scheduler"
        subtitle="Automated scan jobs"
        icon={<Clock size={16} />}
        actions={
          <button
            onClick={() => setShowCreate(true)}
            className="flex items-center gap-2 px-4 py-1.5 rounded-lg bg-indigo/15 hover:bg-indigo/25 border border-indigo/30 text-indigo-bright text-sm font-medium transition-all"
          >
            <Plus size={13} /> New Job
          </button>
        }
      />

      <AnimatePresence>
        {showCreate && (
          <motion.div
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
          >
            <CreateJobPanel onClose={() => setShowCreate(false)} />
          </motion.div>
        )}
      </AnimatePresence>

      {isLoading && <p className="text-ink-subtle text-sm text-center py-12">Loading…</p>}

      {!isLoading && jobs?.length === 0 && (
        <GlowCard className="p-12 text-center">
          <Clock size={32} className="text-ink-faint mx-auto mb-3" />
          <p className="text-ink-subtle text-sm">No jobs scheduled yet</p>
        </GlowCard>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {jobs?.map((job, i) => (
          <motion.div
            key={job.id}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.05 }}
          >
            <JobCard job={job} />
          </motion.div>
        ))}
      </div>
    </div>
  )
}
