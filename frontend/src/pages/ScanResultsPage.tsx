import { useState } from 'react'
import { motion } from 'framer-motion'
import { Search, Play, RefreshCw, ChevronRight } from 'lucide-react'
import { PageHeader } from '@/components/ui/PageHeader'
import { GlowCard } from '@/components/ui/GlowCard'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { GlowProgress } from '@/components/ui/GlowProgress'
import { useScanList, useStartScan } from '@/hooks/useScans'
import { formatBytes, formatRelative } from '@/lib/formatters'
import { useNavigate } from 'react-router-dom'

export default function ScanResultsPage() {
  const [rootPath, setRootPath] = useState('C:\\')
  const { data: scans, isLoading } = useScanList()
  const startScan = useStartScan()
  const nav = useNavigate()

  const sorted = [...(scans ?? [])].sort(
    (a, b) => new Date(b.started_at).getTime() - new Date(a.started_at).getTime()
  )

  return (
    <div>
      <PageHeader
        title="Scan Results"
        subtitle="File system scan history"
        icon={<Search size={16} />}
        actions={
          <div className="flex gap-2">
            <input
              value={rootPath}
              onChange={(e) => setRootPath(e.target.value)}
              className="bg-surface-raised border border-indigo/15 rounded-lg px-3 py-1.5 text-sm font-mono text-ink w-48 focus:outline-none focus:border-indigo/40"
              placeholder="Path to scan"
            />
            <button
              onClick={() => startScan.mutate({ root_path: rootPath })}
              disabled={startScan.isPending}
              className="flex items-center gap-2 px-4 py-1.5 rounded-lg bg-indigo/15 hover:bg-indigo/25 border border-indigo/30 text-indigo-bright text-sm font-medium transition-all disabled:opacity-50"
            >
              {startScan.isPending ? <RefreshCw size={13} className="animate-spin" /> : <Play size={13} />}
              Scan
            </button>
          </div>
        }
      />

      <div className="space-y-3">
        {isLoading && (
          <div className="text-center text-ink-subtle py-12 text-sm">Loading…</div>
        )}
        {!isLoading && sorted.length === 0 && (
          <GlowCard className="p-12 text-center">
            <p className="text-ink-subtle text-sm">No scans yet. Start one above.</p>
          </GlowCard>
        )}
        {sorted.map((scan, i) => (
          <motion.div
            key={scan.scan_id}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.04 }}
          >
            <GlowCard
              className="p-4"
              hover
              onClick={() => nav(`/scans/${scan.scan_id}`)}
            >
              <div className="flex items-center gap-4">
                <StatusBadge status={scan.status} />
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-mono text-ink truncate">{scan.root_path}</p>
                  <p className="text-xs text-ink-subtle mt-0.5">
                    {formatRelative(scan.started_at)} · {scan.total_files.toLocaleString()} files · {formatBytes(scan.total_size_bytes)}
                  </p>
                </div>
                {(scan.status === 'running' || scan.status === 'pending') && (
                  <div className="w-32">
                    <GlowProgress value={scan.progress * 100} size="sm" />
                  </div>
                )}
                {scan.status === 'completed' && (
                  <span className="text-xs font-mono text-amber-bright">
                    {scan.suspicious_files.length} suspicious
                  </span>
                )}
                <ChevronRight size={14} className="text-ink-faint shrink-0" />
              </div>
            </GlowCard>
          </motion.div>
        ))}
      </div>
    </div>
  )
}
