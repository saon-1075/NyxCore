import { motion } from 'framer-motion'
import { Zap, AlertTriangle, ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { GlowCard } from '@/components/ui/GlowCard'
import { GlowProgress } from '@/components/ui/GlowProgress'
import { useStartupResults } from '@/hooks/useStartup'

export function StartupImpactWidget() {
  const { data, isLoading } = useStartupResults()

  const heavy = data?.entries
    .filter((e) => !e.is_system_critical && e.impact_score >= 0.40)
    .sort((a, b) => b.impact_score - a.impact_score)
    .slice(0, 4) ?? []

  const suspiciousCount = data?.summary.suspicious_count ?? 0

  return (
    <GlowCard className="p-5">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Zap size={14} className="text-amber-bright" />
          <h3 className="text-sm font-display font-semibold text-ink">Startup Impact</h3>
        </div>
        <Link
          to="/startup"
          className="flex items-center gap-1 text-xs text-indigo-bright hover:text-indigo transition-colors"
        >
          View all <ArrowRight size={11} />
        </Link>
      </div>

      {/* Suspicious alert */}
      {suspiciousCount > 0 && (
        <div className="flex items-center gap-2 mb-3 p-2.5 rounded-xl bg-crimson/8 border border-crimson/20 text-xs text-crimson-bright">
          <AlertTriangle size={11} className="shrink-0" />
          {suspiciousCount} suspicious startup entr{suspiciousCount === 1 ? 'y' : 'ies'} detected
        </div>
      )}

      {/* Heavy entries list */}
      {isLoading && (
        <p className="text-xs text-ink-subtle text-center py-4">Loading…</p>
      )}

      {!isLoading && !data && (
        <p className="text-xs text-ink-subtle text-center py-4">
          Run startup analysis to see results
        </p>
      )}

      <div className="space-y-3">
        {heavy.map((entry, i) => (
          <motion.div
            key={entry.entry_id}
            initial={{ opacity: 0, x: -6 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: i * 0.06 }}
          >
            <div className="flex items-center justify-between mb-1">
              <p className="text-xs font-medium text-ink truncate flex-1 mr-2">{entry.name}</p>
              <span className="text-[10px] font-mono text-amber-bright shrink-0">
                {(entry.impact_score * 100).toFixed(0)}%
              </span>
            </div>
            <GlowProgress
              value={entry.impact_score * 100}
              size="sm"
              color={entry.impact_score >= 0.65 ? 'crimson' : 'amber'}
            />
            <p className="text-[10px] text-ink-subtle mt-0.5 truncate">{entry.recommendation}</p>
          </motion.div>
        ))}
      </div>

      {data && heavy.length === 0 && (
        <p className="text-xs text-emerald-bright text-center py-3">
          No high-impact startup entries found
        </p>
      )}

      {/* Boot score summary */}
      {data && (
        <div className="mt-4 pt-3 border-t border-indigo/8 flex justify-between text-xs">
          <span className="text-ink-subtle">
            <span className="text-ink font-mono">{data.summary.total_entries}</span> entries
          </span>
          <span className="text-ink-subtle">
            <span className="text-amber-bright font-mono">{data.summary.heavy_count}</span> heavy
          </span>
          <span className="text-ink-subtle">
            <span className="text-emerald-bright font-mono">{data.summary.optional_count}</span> optional
          </span>
        </div>
      )}
    </GlowCard>
  )
}
