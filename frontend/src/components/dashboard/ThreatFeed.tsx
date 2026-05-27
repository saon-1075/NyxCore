import { motion, AnimatePresence } from 'framer-motion'
import { AlertTriangle, ShieldAlert } from 'lucide-react'
import { GlowCard } from '@/components/ui/GlowCard'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { useScanList } from '@/hooks/useScans'
import { formatBytes, riskLabel } from '@/lib/formatters'
import { basename } from '@/lib/pathUtils'

export function ThreatFeed() {
  const { data: scans } = useScanList()

  const threats = scans
    ?.flatMap((s) => s.suspicious_files ?? [])
    .sort((a, b) => b.risk_score - a.risk_score)
    .slice(0, 8) ?? []

  return (
    <GlowCard className="p-5">
      <div className="flex items-center gap-2 mb-4">
        <ShieldAlert size={15} className="text-crimson-bright" />
        <h3 className="text-sm font-display font-semibold text-ink">Threat Feed</h3>
        {threats.length > 0 && (
          <span className="ml-auto badge bg-crimson/15 text-crimson-bright border border-crimson/30 text-xs">
            {threats.length}
          </span>
        )}
      </div>

      <div className="space-y-2 max-h-72 overflow-y-auto scrollbar-thin pr-1">
        <AnimatePresence initial={false}>
          {threats.length === 0 ? (
            <p className="text-xs text-ink-subtle text-center py-8">No threats detected</p>
          ) : (
            threats.map((f, i) => {
              const risk = riskLabel(f.risk_score)
              return (
                <motion.div
                  key={f.path}
                  className="flex items-center gap-3 p-2.5 rounded-xl bg-surface-raised hover:bg-surface-overlay transition-colors"
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: i * 0.04 }}
                >
                  <AlertTriangle
                    size={12}
                    className={
                      risk === 'critical' || risk === 'high'
                        ? 'text-crimson-bright shrink-0'
                        : 'text-amber-bright shrink-0'
                    }
                  />
                  <div className="flex-1 min-w-0">
                    <p className="text-xs font-mono text-ink truncate">{basename(f.path)}</p>
                    <p className="text-[10px] text-ink-subtle">{formatBytes(f.size_bytes)}</p>
                  </div>
                  <StatusBadge status={risk} showDot={false} className="text-[10px] px-1.5 py-0.5" />
                </motion.div>
              )
            })
          )}
        </AnimatePresence>
      </div>
    </GlowCard>
  )
}
