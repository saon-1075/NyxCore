import { motion } from 'framer-motion'
import { HardDrive, AlertTriangle, Copy, Shield } from 'lucide-react'
import { StatCard } from '@/components/dashboard/StatCard'
import { ScanStatusWidget } from '@/components/dashboard/ScanStatusWidget'
import { ThreatFeed } from '@/components/dashboard/ThreatFeed'
import { StartupImpactWidget } from '@/components/dashboard/StartupImpactWidget'
import { CategoryBarChart } from '@/components/charts/CategoryBarChart'
import { RiskRadialChart } from '@/components/charts/RiskRadialChart'
import { StartupCategoryChart } from '@/components/charts/StartupCategoryChart'
import { GlowCard } from '@/components/ui/GlowCard'
import { PageHeader } from '@/components/ui/PageHeader'
import { useScanList } from '@/hooks/useScans'
import { useQuarantineList } from '@/hooks/useQuarantine'
import { formatBytes } from '@/lib/formatters'

const stagger = {
  container: { animate: { transition: { staggerChildren: 0.07 } } },
  item: {
    initial: { opacity: 0, y: 16 },
    animate: { opacity: 1, y: 0, transition: { duration: 0.35 } },
  },
}

export default function DashboardPage() {
  const { data: scans } = useScanList()
  const { data: quarantine } = useQuarantineList()

  const latestCompleted = scans
    ?.filter((s) => s.status === 'completed')
    .sort((a, b) => new Date(b.completed_at!).getTime() - new Date(a.completed_at!).getTime())[0]

  const totalScanned = latestCompleted?.total_size_bytes ?? 0
  const suspicious = latestCompleted?.suspicious_files.length ?? 0
  const qCount = quarantine?.filter((q) => q.status === 'quarantined').length ?? 0

  const critical =
    latestCompleted?.risk_distribution
      ? latestCompleted.risk_distribution.critical + latestCompleted.risk_distribution.high
      : 0

  return (
    <div>
      <PageHeader
        title="Dashboard"
        subtitle="System intelligence overview"
        icon={<HardDrive size={16} />}
      />

      {/* Stat row */}
      <motion.div
        className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6"
        variants={stagger.container}
        initial="initial"
        animate="animate"
      >
        <motion.div variants={stagger.item}>
          <StatCard
            title="Total Scanned"
            value={totalScanned}
            format={formatBytes}
            icon={<HardDrive size={15} />}
            color="indigo"
          />
        </motion.div>
        <motion.div variants={stagger.item}>
          <StatCard
            title="Suspicious Files"
            value={suspicious}
            icon={<AlertTriangle size={15} />}
            color="amber"
          />
        </motion.div>
        <motion.div variants={stagger.item}>
          <StatCard
            title="Critical / High Risk"
            value={critical}
            icon={<Shield size={15} />}
            color="crimson"
          />
        </motion.div>
        <motion.div variants={stagger.item}>
          <StatCard
            title="Quarantined Files"
            value={qCount}
            icon={<Copy size={15} />}
            color="emerald"
          />
        </motion.div>
      </motion.div>

      {/* Main grid */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {/* Scan control */}
        <div className="xl:col-span-1">
          <ScanStatusWidget />
        </div>

        {/* Category chart */}
        <GlowCard className="xl:col-span-2 p-5">
          <h3 className="text-sm font-display font-semibold text-ink mb-4">Storage by Category</h3>
          {latestCompleted?.category_breakdown?.length ? (
            <CategoryBarChart data={latestCompleted.category_breakdown} />
          ) : (
            <div className="h-52 flex items-center justify-center text-ink-subtle text-sm">
              Run a scan to see breakdown
            </div>
          )}
        </GlowCard>

        {/* Risk chart */}
        <GlowCard className="p-5">
          <h3 className="text-sm font-display font-semibold text-ink mb-4">Risk Distribution</h3>
          {latestCompleted?.risk_distribution ? (
            <RiskRadialChart data={latestCompleted.risk_distribution} />
          ) : (
            <div className="h-52 flex items-center justify-center text-ink-subtle text-sm">
              No data yet
            </div>
          )}
        </GlowCard>

        {/* Threat feed */}
        <div className="xl:col-span-2">
          <ThreatFeed />
        </div>

        {/* Startup widget */}
        <div className="xl:col-span-1">
          <StartupImpactWidget />
        </div>

        {/* Startup category distribution chart */}
        <div className="xl:col-span-2">
          <StartupCategoryChart />
        </div>
      </div>
    </div>
  )
}
