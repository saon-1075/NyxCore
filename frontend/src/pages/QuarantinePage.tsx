import { motion } from 'framer-motion'
import { Archive, RotateCcw, Trash2 } from 'lucide-react'
import { PageHeader } from '@/components/ui/PageHeader'
import { GlowCard } from '@/components/ui/GlowCard'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { useQuarantineList, useRestoreFile, useDeleteQuarantined } from '@/hooks/useQuarantine'
import { formatBytes, formatRelative, riskLabel } from '@/lib/formatters'
import { basename } from '@/lib/pathUtils'

export default function QuarantinePage() {
  const { data: items, isLoading } = useQuarantineList()
  const restore = useRestoreFile()
  const del = useDeleteQuarantined()

  const active = items?.filter((i) => i.status === 'quarantined') ?? []
  const archived = items?.filter((i) => i.status !== 'quarantined') ?? []

  const totalSize = active.reduce((acc, i) => acc + i.size_bytes, 0)

  return (
    <div>
      <PageHeader
        title="Quarantine"
        subtitle={`${active.length} files isolated · ${formatBytes(totalSize)}`}
        icon={<Archive size={16} />}
      />

      {isLoading && <p className="text-ink-subtle text-sm text-center py-12">Loading…</p>}

      {active.length > 0 && (
        <GlowCard className="mb-4 overflow-hidden">
          <div className="px-4 py-2.5 border-b border-indigo/8">
            <h3 className="text-sm font-display font-semibold text-ink">Quarantined</h3>
          </div>
          <div className="divide-y divide-indigo/5 max-h-96 overflow-y-auto scrollbar-thin">
            {active.map((item, i) => (
              <motion.div
                key={item.quarantine_id}
                className="grid grid-cols-[1fr_80px_100px_90px_140px] gap-4 px-4 py-3 items-center table-row-hover"
                initial={{ opacity: 0, x: -8 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ delay: i * 0.04 }}
              >
                <div className="min-w-0">
                  <p className="text-sm font-mono text-ink truncate">{basename(item.original_path)}</p>
                  <p className="text-[10px] text-ink-subtle truncate mt-0.5">{item.original_path}</p>
                </div>
                <StatusBadge status={riskLabel(item.risk_score)} showDot={false} className="text-[10px] w-fit" />
                <span className="text-xs font-mono text-ink-muted">{formatBytes(item.size_bytes)}</span>
                <span className="text-xs text-ink-subtle">{formatRelative(item.quarantined_at)}</span>
                <div className="flex gap-2">
                  <button
                    onClick={() => restore.mutate(item.quarantine_id)}
                    disabled={restore.isPending}
                    className="flex items-center gap-1 text-xs text-emerald-bright hover:text-emerald transition-colors"
                  >
                    <RotateCcw size={11} /> Restore
                  </button>
                  <button
                    onClick={() => del.mutate(item.quarantine_id)}
                    disabled={del.isPending}
                    className="flex items-center gap-1 text-xs text-crimson-bright hover:text-crimson transition-colors"
                  >
                    <Trash2 size={11} /> Delete
                  </button>
                </div>
              </motion.div>
            ))}
          </div>
        </GlowCard>
      )}

      {!isLoading && active.length === 0 && (
        <GlowCard className="p-12 text-center mb-4">
          <Archive size={32} className="text-ink-faint mx-auto mb-3" />
          <p className="text-ink-subtle text-sm">Quarantine is empty</p>
        </GlowCard>
      )}

      {archived.length > 0 && (
        <GlowCard className="overflow-hidden opacity-60">
          <div className="px-4 py-2.5 border-b border-indigo/8">
            <h3 className="text-sm font-display font-semibold text-ink-subtle">History ({archived.length})</h3>
          </div>
          <div className="divide-y divide-indigo/5 max-h-48 overflow-y-auto scrollbar-thin">
            {archived.map((item) => (
              <div
                key={item.quarantine_id}
                className="flex items-center gap-4 px-4 py-2.5"
              >
                <StatusBadge status={item.status as 'restored' | 'quarantined'} showDot={false} className="text-[10px]" />
                <p className="text-xs font-mono text-ink-subtle truncate flex-1">{item.original_path}</p>
                <span className="text-xs text-ink-faint">{formatRelative(item.quarantined_at)}</span>
              </div>
            ))}
          </div>
        </GlowCard>
      )}
    </div>
  )
}
