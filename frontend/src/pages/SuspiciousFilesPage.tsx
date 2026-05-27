import { useState, useMemo } from 'react'
import { motion } from 'framer-motion'
import { AlertTriangle, Archive, ChevronDown, ChevronUp } from 'lucide-react'
import { PageHeader } from '@/components/ui/PageHeader'
import { GlowCard } from '@/components/ui/GlowCard'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { RiskFlagChips } from '@/components/ui/RiskFlagChips'
import { useScanList } from '@/hooks/useScans'
import { useQuarantineFile } from '@/hooks/useQuarantine'
import { formatBytes, riskLabel, formatRelative } from '@/lib/formatters'
import { basename } from '@/lib/pathUtils'
import type { FileEntry } from '@/types'

type SortKey = 'risk_score' | 'size_bytes' | 'modified_time'

export default function SuspiciousFilesPage() {
  const { data: scans } = useScanList()
  const quarantine = useQuarantineFile()

  const [sort, setSort] = useState<SortKey>('risk_score')
  const [asc, setAsc] = useState(false)
  const [filter, setFilter] = useState<'all' | 'critical' | 'high' | 'medium'>('all')

  const allFiles: FileEntry[] = useMemo(
    () => scans?.flatMap((s) => s.suspicious_files ?? []) ?? [],
    [scans]
  )

  const filtered = useMemo(() => {
    let f = allFiles
    if (filter !== 'all') f = f.filter((x) => riskLabel(x.risk_score) === filter)
    return [...f].sort((a, b) => {
      const va = a[sort] as number | string
      const vb = b[sort] as number | string
      return (va < vb ? -1 : va > vb ? 1 : 0) * (asc ? 1 : -1)
    })
  }, [allFiles, filter, sort, asc])

  const toggleSort = (key: SortKey) => {
    if (sort === key) setAsc(!asc)
    else { setSort(key); setAsc(false) }
  }

  const SortIcon = ({ k }: { k: SortKey }) =>
    sort === k ? (asc ? <ChevronUp size={11} /> : <ChevronDown size={11} />) : null

  return (
    <div>
      <PageHeader
        title="Suspicious Files"
        subtitle={`${filtered.length} files flagged`}
        icon={<AlertTriangle size={16} />}
      />

      {/* Filters */}
      <div className="flex gap-2 mb-4">
        {(['all', 'critical', 'high', 'medium'] as const).map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`px-3 py-1 rounded-lg text-xs font-medium transition-all ${
              filter === f
                ? 'bg-indigo/20 border border-indigo/40 text-indigo-bright'
                : 'bg-surface-raised border border-indigo/10 text-ink-subtle hover:text-ink'
            }`}
          >
            {f.charAt(0).toUpperCase() + f.slice(1)}
          </button>
        ))}
      </div>

      <GlowCard className="overflow-hidden">
        {/* Table head */}
        <div className="grid grid-cols-[1fr_100px_100px_100px_80px] gap-4 px-4 py-2.5 border-b border-indigo/8 text-xs text-ink-subtle">
          <span>File</span>
          <button className="flex items-center gap-1 hover:text-ink" onClick={() => toggleSort('risk_score')}>
            Risk <SortIcon k="risk_score" />
          </button>
          <button className="flex items-center gap-1 hover:text-ink" onClick={() => toggleSort('size_bytes')}>
            Size <SortIcon k="size_bytes" />
          </button>
          <button className="flex items-center gap-1 hover:text-ink" onClick={() => toggleSort('modified_time')}>
            Modified <SortIcon k="modified_time" />
          </button>
          <span>Action</span>
        </div>

        {/* Rows */}
        <div className="divide-y divide-indigo/5 max-h-[calc(100vh-280px)] overflow-y-auto scrollbar-thin">
          {filtered.length === 0 && (
            <p className="text-center text-ink-subtle text-sm py-12">No files match</p>
          )}
          {filtered.map((f, i) => (
            <motion.div
              key={f.path + i}
              className="grid grid-cols-[1fr_100px_100px_100px_80px] gap-4 px-4 py-3 items-start table-row-hover"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: Math.min(i * 0.02, 0.3) }}
            >
              <div className="min-w-0">
                <p className="text-sm font-mono text-ink truncate">{basename(f.path)}</p>
                <p className="text-[10px] text-ink-subtle truncate mt-0.5">{f.path}</p>
                <RiskFlagChips flags={f.risk_flags} />
              </div>
              <div className="pt-0.5"><StatusBadge status={riskLabel(f.risk_score)} className="w-fit" /></div>
              <span className="text-xs font-mono text-ink-muted pt-0.5">{formatBytes(f.size_bytes)}</span>
              <span className="text-xs text-ink-subtle pt-0.5">{formatRelative(f.modified_time)}</span>
              <button
                onClick={() => quarantine.mutate(f.path)}
                disabled={quarantine.isPending}
                className="flex items-center gap-1 text-xs text-amber-bright hover:text-amber transition-colors disabled:opacity-50 pt-0.5"
              >
                <Archive size={11} /> Quarantine
              </button>
            </motion.div>
          ))}
        </div>
      </GlowCard>
    </div>
  )
}
