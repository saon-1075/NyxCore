import { useParams, useNavigate } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowLeft, AlertTriangle, Archive } from 'lucide-react'
import { PageHeader } from '@/components/ui/PageHeader'
import { GlowCard } from '@/components/ui/GlowCard'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { GlowProgress } from '@/components/ui/GlowProgress'
import { RiskFlagChips } from '@/components/ui/RiskFlagChips'
import { CategoryBarChart } from '@/components/charts/CategoryBarChart'
import { RiskRadialChart } from '@/components/charts/RiskRadialChart'
import { useScan } from '@/hooks/useScans'
import { useQuarantineFile } from '@/hooks/useQuarantine'
import { formatBytes, formatDate, riskLabel } from '@/lib/formatters'
import { basename } from '@/lib/pathUtils'

export default function ScanDetailPage() {
  const { scanId } = useParams<{ scanId: string }>()
  const nav = useNavigate()
  const { data: scan, isLoading } = useScan(scanId ?? null)
  const quarantine = useQuarantineFile()

  if (isLoading) return <p className="text-ink-subtle text-sm py-12 text-center">Loading…</p>
  if (!scan) return <p className="text-crimson-bright text-sm py-12 text-center">Scan not found</p>

  const isActive = scan.status === 'running' || scan.status === 'pending'

  return (
    <div>
      <PageHeader
        title={`Scan: ${scan.scan_id.slice(0, 8)}…`}
        subtitle={scan.root_path}
        icon={
          <button onClick={() => nav('/scans')} className="text-ink-subtle hover:text-ink">
            <ArrowLeft size={16} />
          </button>
        }
        actions={<StatusBadge status={scan.status} />}
      />

      {isActive && (
        <GlowCard className="p-4 mb-4">
          <GlowProgress value={scan.progress * 100} showLabel size="lg" />
        </GlowCard>
      )}

      {/* Summary cards */}
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
        {[
          { label: 'Total Files', value: scan.total_files.toLocaleString() },
          { label: 'Total Size', value: formatBytes(scan.total_size_bytes) },
          { label: 'Suspicious', value: scan.suspicious_files.length.toLocaleString() },
          { label: 'Started', value: formatDate(scan.started_at, 'HH:mm MMM d') },
        ].map(({ label, value }) => (
          <GlowCard key={label} className="p-4">
            <p className="text-xl font-display font-bold text-ink metric-number">{value}</p>
            <p className="text-xs text-ink-subtle mt-1">{label}</p>
          </GlowCard>
        ))}
      </div>

      {/* Charts */}
      {scan.status === 'completed' && (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 mb-6">
          <GlowCard className="p-5">
            <h3 className="text-sm font-display font-semibold text-ink mb-4">Categories</h3>
            {scan.category_breakdown?.length ? (
              <CategoryBarChart data={scan.category_breakdown} />
            ) : <p className="text-ink-subtle text-sm text-center py-8">No data</p>}
          </GlowCard>
          <GlowCard className="p-5">
            <h3 className="text-sm font-display font-semibold text-ink mb-4">Risk Distribution</h3>
            {scan.risk_distribution ? (
              <RiskRadialChart data={scan.risk_distribution} />
            ) : <p className="text-ink-subtle text-sm text-center py-8">No data</p>}
          </GlowCard>
        </div>
      )}

      {/* Suspicious files */}
      {scan.suspicious_files.length > 0 && (
        <GlowCard className="overflow-hidden">
          <div className="px-4 py-3 border-b border-indigo/8 flex items-center gap-2">
            <AlertTriangle size={14} className="text-amber-bright" />
            <h3 className="text-sm font-display font-semibold text-ink">
              Suspicious Files ({scan.suspicious_files.length})
            </h3>
          </div>
          <div className="divide-y divide-indigo/5 max-h-[400px] overflow-y-auto scrollbar-thin">
            {[...scan.suspicious_files]
              .sort((a, b) => b.risk_score - a.risk_score)
              .map((f, i) => (
                <motion.div
                  key={f.path + i}
                  className="grid grid-cols-[1fr_80px_90px_90px_100px] gap-4 px-4 py-3 items-start table-row-hover"
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ delay: Math.min(i * 0.02, 0.4) }}
                >
                  <div className="min-w-0">
                    <p className="text-sm font-mono text-ink truncate">{basename(f.path)}</p>
                    <p className="text-[10px] text-ink-subtle truncate">{f.path}</p>
                    <RiskFlagChips flags={f.risk_flags} />
                  </div>
                  <div className="pt-0.5"><StatusBadge status={riskLabel(f.risk_score)} showDot={false} className="text-[10px] w-fit" /></div>
                  <span className="text-xs font-mono text-ink-muted pt-0.5">{formatBytes(f.size_bytes)}</span>
                  <span className="text-xs font-mono text-ink-subtle pt-0.5">{f.risk_score.toFixed(2)}</span>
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
      )}
    </div>
  )
}
