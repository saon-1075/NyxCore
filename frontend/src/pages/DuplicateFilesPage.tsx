import { useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Copy, Play, RefreshCw, ChevronDown, ChevronRight } from 'lucide-react'
import { PageHeader } from '@/components/ui/PageHeader'
import { GlowCard } from '@/components/ui/GlowCard'
import { GlowProgress } from '@/components/ui/GlowProgress'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { DuplicateWasteChart } from '@/components/charts/DuplicateWasteChart'
import { useStartDuplicateScan, useDuplicateScan } from '@/hooks/useDuplicates'
import { formatBytes, formatDuration } from '@/lib/formatters'
import { basename } from '@/lib/pathUtils'

export default function DuplicateFilesPage() {
  const [rootPath, setRootPath] = useState('C:\\')
  const [scanId, setScanId] = useState<string | null>(null)
  const [expanded, setExpanded] = useState<Set<string>>(new Set())

  const startScan = useStartDuplicateScan()
  const { data: result } = useDuplicateScan(scanId)

  const handleStart = async () => {
    const res = await startScan.mutateAsync({ rootPath })
    setScanId(res.scan_id)
  }

  const toggleGroup = (hash: string) => {
    setExpanded((prev) => {
      const next = new Set(prev)
      next.has(hash) ? next.delete(hash) : next.add(hash)
      return next
    })
  }

  const isActive = result?.status === 'running' || result?.status === 'pending'

  return (
    <div>
      <PageHeader
        title="Duplicate Files"
        subtitle="SHA-256 content deduplication"
        icon={<Copy size={16} />}
        actions={
          <div className="flex gap-2">
            <input
              value={rootPath}
              onChange={(e) => setRootPath(e.target.value)}
              className="bg-surface-raised border border-indigo/15 rounded-lg px-3 py-1.5 text-sm font-mono text-ink w-48 focus:outline-none focus:border-indigo/40"
              placeholder="Root path"
            />
            <button
              onClick={handleStart}
              disabled={startScan.isPending || isActive}
              className="flex items-center gap-2 px-4 py-1.5 rounded-lg bg-indigo/15 hover:bg-indigo/25 border border-indigo/30 text-indigo-bright text-sm font-medium transition-all disabled:opacity-50"
            >
              {(startScan.isPending || isActive) ? (
                <RefreshCw size={13} className="animate-spin" />
              ) : (
                <Play size={13} />
              )}
              Find Duplicates
            </button>
          </div>
        }
      />

      {/* Status / progress */}
      {result && (
        <GlowCard className="p-4 mb-4">
          <div className="flex items-center gap-3">
            <StatusBadge status={result.status} />
            {isActive && <GlowProgress value={50} className="flex-1" />}
            {result.status === 'completed' && result.summary && (
              <div className="flex gap-6 text-xs font-mono">
                <span className="text-ink-subtle">
                  <span className="text-crimson-bright">{result.summary.total_duplicate_groups}</span> groups
                </span>
                <span className="text-ink-subtle">
                  <span className="text-amber-bright">{formatBytes(result.summary.total_wasted_bytes)}</span> wasted
                </span>
                <span className="text-ink-subtle">
                  {formatDuration(result.summary.scan_duration_seconds)}
                </span>
              </div>
            )}
          </div>
        </GlowCard>
      )}

      {/* Chart + groups */}
      {result?.status === 'completed' && result.groups.length > 0 && (
        <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          <GlowCard className="p-5">
            <h3 className="text-sm font-display font-semibold text-ink mb-4">Waste by Group</h3>
            <DuplicateWasteChart groups={result.groups} />
          </GlowCard>

          <div className="xl:col-span-2 space-y-2">
            {result.groups.map((group, gi) => (
              <GlowCard key={group.hash} className="overflow-hidden">
                <button
                  className="w-full flex items-center gap-3 p-4 text-left hover:bg-indigo/5 transition-colors"
                  onClick={() => toggleGroup(group.hash)}
                >
                  {expanded.has(group.hash) ? (
                    <ChevronDown size={13} className="text-ink-subtle shrink-0" />
                  ) : (
                    <ChevronRight size={13} className="text-ink-subtle shrink-0" />
                  )}
                  <div className="flex-1 min-w-0">
                    <p className="text-xs font-mono text-ink-subtle truncate">
                      SHA256: {group.hash.slice(0, 16)}…
                    </p>
                  </div>
                  <div className="flex gap-4 text-xs font-mono shrink-0">
                    <span className="text-ink-muted">{group.file_count} copies</span>
                    <span className="text-crimson-bright">{formatBytes(group.wasted_bytes)} wasted</span>
                    <span className="text-ink-subtle">{formatBytes(group.file_size_bytes)} each</span>
                  </div>
                </button>

                <AnimatePresence>
                  {expanded.has(group.hash) && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: 0.2 }}
                      className="overflow-hidden"
                    >
                      <div className="px-4 pb-3 space-y-1.5 border-t border-indigo/8">
                        {group.files.map((f) => (
                          <div key={f.path} className="flex items-center gap-3 py-1.5">
                            <div className="w-1 h-1 rounded-full bg-indigo-bright shrink-0 ml-2" />
                            <p className="text-xs font-mono text-ink-muted truncate flex-1">{f.path}</p>
                            <span className="text-[10px] text-ink-subtle shrink-0">{formatBytes(f.size_bytes)}</span>
                          </div>
                        ))}
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </GlowCard>
            ))}
          </div>
        </div>
      )}

      {result?.status === 'completed' && result.groups.length === 0 && (
        <GlowCard className="p-12 text-center">
          <p className="text-ink-subtle text-sm">No duplicate files found.</p>
        </GlowCard>
      )}
    </div>
  )
}
