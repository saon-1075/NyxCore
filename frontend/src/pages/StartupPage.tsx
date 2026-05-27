import { useState, useMemo } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Zap, RefreshCw, AlertTriangle, Shield, ChevronDown,
  ChevronUp, Info, Clock, HardDrive,
} from 'lucide-react'
import { PageHeader } from '@/components/ui/PageHeader'
import { GlowCard } from '@/components/ui/GlowCard'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { GlowProgress } from '@/components/ui/GlowProgress'
import { useStartupResults, useStartupAnalyze } from '@/hooks/useStartup'
import { formatBytes, formatRelative } from '@/lib/formatters'
import { basename } from '@/lib/pathUtils'
import type { StartupEntry, StartupCategory, ImpactLevel } from '@/types'

// ── Helpers ──────────────────────────────────────────────────────────────────

const IMPACT_COLOR: Record<ImpactLevel, string> = {
  high:    'text-crimson-bright',
  medium:  'text-amber-bright',
  low:     'text-indigo-bright',
  minimal: 'text-ink-subtle',
}

const CATEGORY_COLOR: Record<StartupCategory, string> = {
  'System Critical':    'bg-indigo/15 text-indigo-bright border-indigo/30',
  'Productivity':       'bg-cyan/15 text-cyan-bright border-cyan/30',
  'Background Utility': 'bg-violet-bright/15 text-violet-bright border-violet-bright/30',
  'Suspicious':         'bg-crimson/20 text-crimson-bright border-crimson/40',
  'Heavy Startup':      'bg-amber/15 text-amber-bright border-amber/30',
  'Optional':           'bg-emerald/15 text-emerald-bright border-emerald/30',
  'Unknown':            'bg-ink-faint/30 text-ink-muted border-ink-faint/20',
}

function ImpactBar({ score }: { score: number }) {
  const color =
    score >= 0.65 ? 'crimson' as const
    : score >= 0.40 ? 'amber' as const
    : score >= 0.18 ? 'indigo' as const
    : 'emerald' as const
  return <GlowProgress value={score * 100} size="sm" color={color} />
}

// ── Summary cards ─────────────────────────────────────────────────────────────

function SummaryBar({ data }: { data: ReturnType<typeof useStartupResults>['data'] }) {
  if (!data) return null
  const s = data.summary
  const stats = [
    { label: 'Total',        value: s.total_entries,   color: 'text-ink' },
    { label: 'Heavy',        value: s.heavy_count,      color: 'text-crimson-bright' },
    { label: 'Suspicious',   value: s.suspicious_count, color: 'text-amber-bright' },
    { label: 'System',       value: s.system_critical,  color: 'text-indigo-bright' },
    { label: 'Optional',     value: s.optional_count,   color: 'text-emerald-bright' },
  ]
  return (
    <div className="grid grid-cols-5 gap-3 mb-6">
      {stats.map(({ label, value, color }) => (
        <GlowCard key={label} className="p-4 text-center">
          <p className={`text-2xl font-display font-bold metric-number ${color}`}>{value}</p>
          <p className="text-xs text-ink-subtle mt-1">{label}</p>
        </GlowCard>
      ))}
    </div>
  )
}

// ── Entry row / detail ────────────────────────────────────────────────────────

function EntryRow({ entry, idx }: { entry: StartupEntry; idx: number }) {
  const [expanded, setExpanded] = useState(false)

  return (
    <motion.div
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(idx * 0.025, 0.5) }}
      className="border-b border-indigo/5 last:border-0"
    >
      {/* Main row */}
      <button
        className="w-full grid grid-cols-[1fr_130px_100px_110px_36px] gap-4 px-4 py-3.5 items-center text-left hover:bg-indigo/[4%] transition-colors"
        onClick={() => setExpanded(!expanded)}
      >
        {/* Name + path */}
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <p className="text-sm font-medium text-ink truncate">{entry.name}</p>
            {!entry.file_exists && (
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-crimson/20 text-crimson-bright border border-crimson/30 shrink-0">
                missing
              </span>
            )}
          </div>
          <p className="text-[10px] font-mono text-ink-subtle truncate mt-0.5">
            {entry.executable_path || entry.raw_command}
          </p>
        </div>

        {/* Category badge */}
        <span className={`badge text-[10px] w-fit border ${CATEGORY_COLOR[entry.category]}`}>
          {entry.category}
        </span>

        {/* Impact bar */}
        <div className="space-y-0.5">
          <ImpactBar score={entry.impact_score} />
          <p className={`text-[10px] font-mono ${IMPACT_COLOR[entry.impact_level]}`}>
            {(entry.impact_score * 100).toFixed(0)}% · {entry.impact_level}
          </p>
        </div>

        {/* Location */}
        <p className="text-[10px] font-mono text-ink-subtle truncate">{entry.location}</p>

        {expanded ? (
          <ChevronUp size={13} className="text-ink-subtle" />
        ) : (
          <ChevronDown size={13} className="text-ink-subtle" />
        )}
      </button>

      {/* Expanded detail */}
      <AnimatePresence>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }}
            className="overflow-hidden"
          >
            <div className="px-4 pb-4 pt-1 grid grid-cols-1 xl:grid-cols-2 gap-4">
              {/* Recommendation */}
              <div className="p-3 rounded-xl bg-surface-raised border border-indigo/10">
                <div className="flex items-center gap-2 mb-1.5">
                  <Info size={11} className="text-indigo-bright" />
                  <span className="text-xs font-medium text-ink">{entry.recommendation}</span>
                </div>
                <p className="text-xs text-ink-subtle leading-relaxed">{entry.recommendation_reason}</p>
              </div>

              {/* Metadata grid */}
              <div className="grid grid-cols-2 gap-2 text-xs">
                {[
                  ['Publisher',   entry.publisher ?? 'Unknown'],
                  ['File Size',   entry.file_size_bytes ? formatBytes(entry.file_size_bytes) : 'N/A'],
                  ['Risk Score',  `${(entry.risk_score * 100).toFixed(0)}%`],
                  ['Enabled',     entry.is_enabled ? 'Yes' : 'No'],
                ].map(([k, v]) => (
                  <div key={k} className="bg-surface-overlay rounded-lg px-3 py-2">
                    <p className="text-ink-subtle text-[10px] uppercase tracking-wider">{k}</p>
                    <p className="font-mono text-ink-muted mt-0.5">{v}</p>
                  </div>
                ))}
              </div>

              {/* Risk flags */}
              {entry.risk_flags.length > 0 && (
                <div className="xl:col-span-2 flex flex-wrap gap-2">
                  {entry.risk_flags.map((flag) => (
                    <span
                      key={flag}
                      className="text-[10px] px-2 py-1 rounded-lg bg-crimson/10 text-crimson-bright border border-crimson/20"
                    >
                      ⚠ {flag}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.div>
  )
}

// ── Filter bar ────────────────────────────────────────────────────────────────

type FilterTab = 'all' | 'heavy' | 'suspicious' | 'optional' | 'system'

const FILTER_LABELS: Record<FilterTab, string> = {
  all:        'All',
  heavy:      'Heavy',
  suspicious: 'Suspicious',
  optional:   'Optional',
  system:     'System',
}

function filterEntries(entries: StartupEntry[], tab: FilterTab): StartupEntry[] {
  switch (tab) {
    case 'heavy':      return entries.filter((e) => e.impact_score >= 0.55)
    case 'suspicious': return entries.filter((e) => e.risk_score >= 0.40)
    case 'optional':   return entries.filter((e) =>
      ['Optional', 'Background Utility'].includes(e.category))
    case 'system':     return entries.filter((e) => e.is_system_critical)
    default:           return entries
  }
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function StartupPage() {
  const { data, isLoading, error } = useStartupResults()
  const analyze = useStartupAnalyze()
  const [tab, setTab] = useState<FilterTab>('all')
  const [sortBy, setSortBy] = useState<'impact' | 'risk' | 'name'>('impact')
  const [sortAsc, setSortAsc] = useState(false)

  const entries = useMemo(() => {
    const base = filterEntries(data?.entries ?? [], tab)
    return [...base].sort((a, b) => {
      let va: number | string, vb: number | string
      if (sortBy === 'impact') { va = a.impact_score; vb = b.impact_score }
      else if (sortBy === 'risk') { va = a.risk_score; vb = b.risk_score }
      else { va = a.name.toLowerCase(); vb = b.name.toLowerCase() }
      return (va < vb ? -1 : va > vb ? 1 : 0) * (sortAsc ? 1 : -1)
    })
  }, [data, tab, sortBy, sortAsc])

  const toggleSort = (key: typeof sortBy) => {
    if (sortBy === key) setSortAsc(!sortAsc)
    else { setSortBy(key); setSortAsc(false) }
  }

  const SortArrow = ({ k }: { k: typeof sortBy }) =>
    sortBy === k ? (
      sortAsc ? <ChevronUp size={11} /> : <ChevronDown size={11} />
    ) : null

  return (
    <div>
      <PageHeader
        title="Startup Analyzer"
        subtitle="Boot impact analysis — read-only, no automatic changes"
        icon={<Zap size={16} />}
        actions={
          <button
            onClick={() => analyze.mutate()}
            disabled={analyze.isPending}
            className="flex items-center gap-2 px-4 py-1.5 rounded-lg bg-indigo/15 hover:bg-indigo/25 border border-indigo/30 text-indigo-bright text-sm font-medium transition-all disabled:opacity-50"
          >
            <RefreshCw size={13} className={analyze.isPending ? 'animate-spin' : ''} />
            {analyze.isPending ? 'Analyzing…' : 'Run Analysis'}
          </button>
        }
      />

      {/* Safety notice */}
      <div className="flex items-center gap-2 mb-5 p-3 rounded-xl bg-emerald/5 border border-emerald/15 text-xs text-emerald-bright">
        <Shield size={13} className="shrink-0" />
        Read-only analysis. No registry writes, no automatic changes. Recommendations only.
        {data?.summary.analyzed_at && (
          <span className="ml-auto text-ink-subtle">
            Last analyzed {formatRelative(data.summary.analyzed_at)}
          </span>
        )}
      </div>

      {/* Summary stat row */}
      <SummaryBar data={data} />

      {/* Empty / loading states */}
      {isLoading && (
        <GlowCard className="p-12 text-center">
          <p className="text-ink-subtle text-sm">Loading cached results…</p>
        </GlowCard>
      )}

      {!isLoading && !data && !error && (
        <GlowCard className="p-12 text-center">
          <Zap size={36} className="text-ink-faint mx-auto mb-3" />
          <p className="text-ink-subtle text-sm mb-4">No analysis yet</p>
          <button
            onClick={() => analyze.mutate()}
            disabled={analyze.isPending}
            className="px-5 py-2 rounded-xl bg-indigo/15 hover:bg-indigo/25 border border-indigo/30 text-indigo-bright text-sm font-medium transition-all disabled:opacity-50"
          >
            {analyze.isPending ? 'Running…' : 'Run First Analysis'}
          </button>
        </GlowCard>
      )}

      {analyze.isPending && (
        <GlowCard className="p-6 mb-4">
          <div className="flex items-center gap-3">
            <RefreshCw size={14} className="text-indigo-bright animate-spin" />
            <p className="text-sm text-ink">Scanning startup entries…</p>
            <span className="text-xs text-ink-subtle">Scheduled tasks may take up to 20s</span>
          </div>
        </GlowCard>
      )}

      {data && (
        <>
          {/* Filter tabs */}
          <div className="flex gap-2 mb-4 flex-wrap">
            {(Object.keys(FILTER_LABELS) as FilterTab[]).map((t) => (
              <button
                key={t}
                onClick={() => setTab(t)}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition-all ${
                  tab === t
                    ? 'bg-indigo/20 border border-indigo/40 text-indigo-bright'
                    : 'bg-surface-raised border border-indigo/10 text-ink-subtle hover:text-ink'
                }`}
              >
                {FILTER_LABELS[t]}
                {t !== 'all' && (
                  <span className="ml-1.5 text-ink-faint">
                    ({filterEntries(data.entries, t).length})
                  </span>
                )}
              </button>
            ))}
          </div>

          {/* Table */}
          <GlowCard className="overflow-hidden">
            {/* Table header */}
            <div className="grid grid-cols-[1fr_130px_100px_110px_36px] gap-4 px-4 py-2.5 border-b border-indigo/8 text-xs text-ink-subtle">
              <button className="flex items-center gap-1 hover:text-ink text-left" onClick={() => toggleSort('name')}>
                Application <SortArrow k="name" />
              </button>
              <span>Category</span>
              <button className="flex items-center gap-1 hover:text-ink" onClick={() => toggleSort('impact')}>
                Impact <SortArrow k="impact" />
              </button>
              <span>Source</span>
              <span />
            </div>

            {/* Rows */}
            <div className="max-h-[calc(100vh-380px)] overflow-y-auto scrollbar-thin">
              {entries.length === 0 ? (
                <p className="text-center text-ink-subtle text-sm py-12">No entries match this filter</p>
              ) : (
                entries.map((entry, i) => (
                  <EntryRow key={entry.entry_id} entry={entry} idx={i} />
                ))
              )}
            </div>
          </GlowCard>
        </>
      )}
    </div>
  )
}
