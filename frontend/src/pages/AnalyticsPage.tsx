import { motion } from 'framer-motion'
import { BarChart3 } from 'lucide-react'
import { PageHeader } from '@/components/ui/PageHeader'
import { GlowCard } from '@/components/ui/GlowCard'
import { CategoryBarChart } from '@/components/charts/CategoryBarChart'
import { RiskRadialChart } from '@/components/charts/RiskRadialChart'
import { useScanList } from '@/hooks/useScans'
import { formatBytes, formatDuration } from '@/lib/formatters'

export default function AnalyticsPage() {
  const { data: scans } = useScanList()

  const completed = scans?.filter((s) => s.status === 'completed') ?? []
  const latest = completed[0]

  const avgFiles =
    completed.length > 0
      ? completed.reduce((s, x) => s + x.total_files, 0) / completed.length
      : 0

  const totalWaste = completed.reduce((s, x) => s + x.total_size_bytes, 0)

  return (
    <div>
      <PageHeader
        title="Analytics"
        subtitle="Scan trends and storage insights"
        icon={<BarChart3 size={16} />}
      />

      {/* Summary row */}
      <div className="grid grid-cols-3 gap-4 mb-6">
        {[
          { label: 'Scans Run', value: completed.length.toLocaleString() },
          { label: 'Avg Files / Scan', value: Math.round(avgFiles).toLocaleString() },
          { label: 'Total Scanned', value: formatBytes(totalWaste) },
        ].map(({ label, value }, i) => (
          <motion.div
            key={label}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.07 }}
          >
            <GlowCard className="p-5">
              <p className="text-2xl font-display font-bold text-ink metric-number">{value}</p>
              <p className="text-xs text-ink-subtle mt-1">{label}</p>
            </GlowCard>
          </motion.div>
        ))}
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <GlowCard className="p-5">
          <h3 className="text-sm font-display font-semibold text-ink mb-4">
            Storage by Category (Latest Scan)
          </h3>
          {latest?.category_breakdown?.length ? (
            <CategoryBarChart data={latest.category_breakdown} />
          ) : (
            <div className="h-52 flex items-center justify-center text-ink-subtle text-sm">
              No scan data
            </div>
          )}
        </GlowCard>

        <GlowCard className="p-5">
          <h3 className="text-sm font-display font-semibold text-ink mb-4">
            Risk Distribution (Latest Scan)
          </h3>
          {latest?.risk_distribution ? (
            <RiskRadialChart data={latest.risk_distribution} />
          ) : (
            <div className="h-52 flex items-center justify-center text-ink-subtle text-sm">
              No scan data
            </div>
          )}
        </GlowCard>

        {/* Scan history table */}
        <GlowCard className="xl:col-span-2 overflow-hidden">
          <div className="px-5 py-3 border-b border-indigo/8">
            <h3 className="text-sm font-display font-semibold text-ink">Scan History</h3>
          </div>
          <div className="divide-y divide-indigo/5 max-h-72 overflow-y-auto scrollbar-thin">
            {completed.length === 0 && (
              <p className="text-center text-ink-subtle text-sm py-8">No completed scans</p>
            )}
            {completed.map((s) => (
              <div
                key={s.scan_id}
                className="grid grid-cols-[1fr_80px_80px_100px] gap-4 px-5 py-3 text-xs"
              >
                <span className="font-mono text-ink-muted truncate">{s.root_path}</span>
                <span className="font-mono text-ink-subtle">{s.total_files.toLocaleString()} files</span>
                <span className="font-mono text-ink-subtle">{formatBytes(s.total_size_bytes)}</span>
                <span className="text-amber-bright font-mono">{s.suspicious_files.length} suspicious</span>
              </div>
            ))}
          </div>
        </GlowCard>
      </div>
    </div>
  )
}
