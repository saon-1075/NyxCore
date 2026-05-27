import { motion, AnimatePresence } from 'framer-motion'
import { Play, Square, RefreshCw, Cpu } from 'lucide-react'
import { useState } from 'react'
import { GlowCard } from '@/components/ui/GlowCard'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { useStartScan, useCancelScan, useScanList } from '@/hooks/useScans'
import { formatBytes } from '@/lib/formatters'

function LiveCounter({ value, suffix = '' }: { value: number; suffix?: string }) {
  return (
    <motion.span
      key={value}
      initial={{ opacity: 0.6, y: -4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18 }}
      className="tabular-nums"
    >
      {value.toLocaleString()}{suffix}
    </motion.span>
  )
}

export function ScanStatusWidget() {
  const [rootPath, setRootPath] = useState('C:\\')
  const { data: scans } = useScanList()
  const startScan = useStartScan()
  const cancelScan = useCancelScan()

  const latestScan = scans?.sort(
    (a, b) => new Date(b.started_at).getTime() - new Date(a.started_at).getTime()
  )[0]

  const isRunning = latestScan?.status === 'running'
  const isPending = latestScan?.status === 'pending'
  const isActive  = isRunning || isPending

  const truncatePath = (p: string, maxLen = 52) =>
    p.length > maxLen ? '…' + p.slice(-(maxLen - 1)) : p

  return (
    <GlowCard className="p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-display font-semibold text-ink">Scan Control</h3>
        {latestScan && <StatusBadge status={latestScan.status} />}
      </div>

      {/* Path input */}
      <div className="mb-4">
        <label className="section-label mb-1.5 block">Root Path</label>
        <input
          type="text"
          value={rootPath}
          onChange={(e) => setRootPath(e.target.value)}
          disabled={isActive}
          className="w-full bg-surface-raised border border-indigo/15 rounded-lg px-3 py-2 text-sm font-mono text-ink placeholder-ink-subtle focus:outline-none focus:border-indigo/40 disabled:opacity-50"
          placeholder="C:\ or /home/user"
        />
      </div>

      {/* Live progress panel */}
      <AnimatePresence>
        {isActive && latestScan && (
          <motion.div
            key="live"
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: 'auto' }}
            exit={{ opacity: 0, height: 0 }}
            className="mb-4 overflow-hidden"
          >
            {isPending ? (
              <div className="flex items-center gap-2 text-xs text-ink-subtle font-mono py-2">
                <RefreshCw size={12} className="animate-spin text-indigo-bright" />
                Waiting to start…
              </div>
            ) : (
              <div className="rounded-xl bg-indigo/5 border border-indigo/15 p-3 space-y-2.5">
                {/* Counters row */}
                <div className="flex items-center gap-1.5">
                  <Cpu size={11} className="text-indigo-bright flex-shrink-0" />
                  <span className="text-xs font-mono text-indigo-bright">
                    <LiveCounter value={latestScan.files_scanned} /> files
                  </span>
                  <span className="text-xs text-ink-subtle font-mono">·</span>
                  <span className="text-xs font-mono text-ink-subtle">
                    {formatBytes(latestScan.bytes_scanned)}
                  </span>
                </div>

                {/* Scanning pulse bar */}
                <div className="relative h-1.5 rounded-full bg-indigo/10 overflow-hidden">
                  <motion.div
                    className="absolute inset-y-0 left-0 bg-gradient-to-r from-indigo/60 to-violet/70 rounded-full"
                    animate={{ x: ['-100%', '100%'] }}
                    transition={{ repeat: Infinity, duration: 1.6, ease: 'easeInOut' }}
                    style={{ width: '40%' }}
                  />
                </div>

                {/* Current path */}
                {latestScan.current_path && (
                  <p
                    className="text-[10px] font-mono text-ink-subtle truncate leading-tight"
                    title={latestScan.current_path}
                  >
                    {truncatePath(latestScan.current_path)}
                  </p>
                )}
              </div>
            )}
          </motion.div>
        )}
      </AnimatePresence>

      {/* Last scan summary */}
      {latestScan && !isActive && latestScan.status === 'completed' && (
        <div className="mb-4 p-3 rounded-xl bg-emerald/5 border border-emerald/15 text-xs font-mono text-emerald-bright space-y-1">
          <p>{latestScan.total_files.toLocaleString()} files · {formatBytes(latestScan.total_size_bytes)}</p>
          <p>{latestScan.suspicious_files.length} suspicious detected</p>
        </div>
      )}

      {/* Error summary */}
      {latestScan && latestScan.status === 'failed' && (
        <div className="mb-4 p-3 rounded-xl bg-crimson/5 border border-crimson/15 text-xs font-mono text-crimson-bright">
          Scan failed{latestScan.error_message ? `: ${latestScan.error_message}` : ''}
        </div>
      )}

      {/* Actions */}
      <div className="flex gap-2">
        {isActive ? (
          <button
            onClick={() => cancelScan.mutate(latestScan!.scan_id)}
            className="flex-1 flex items-center justify-center gap-2 py-2 rounded-xl bg-crimson/15 hover:bg-crimson/25 border border-crimson/30 text-crimson-bright text-sm font-medium transition-all"
          >
            <Square size={13} /> Cancel
          </button>
        ) : (
          <button
            onClick={() => startScan.mutate({ root_path: rootPath })}
            disabled={startScan.isPending}
            className="flex-1 flex items-center justify-center gap-2 py-2 rounded-xl bg-indigo/15 hover:bg-indigo/25 border border-indigo/30 text-indigo-bright text-sm font-medium transition-all disabled:opacity-50"
          >
            {startScan.isPending ? (
              <RefreshCw size={13} className="animate-spin" />
            ) : (
              <Play size={13} />
            )}
            Start Scan
          </button>
        )}
      </div>
    </GlowCard>
  )
}
