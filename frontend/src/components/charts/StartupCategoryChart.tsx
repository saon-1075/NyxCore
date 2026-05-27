import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import { GlowCard } from '@/components/ui/GlowCard'
import { Zap, ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useStartupResults } from '@/hooks/useStartup'
import type { StartupEntry } from '@/types'

const CATEGORY_META: Record<string, { color: string; short: string }> = {
  'System Critical':     { color: '#10b981', short: 'Critical' },
  'Heavy Startup':       { color: '#f59e0b', short: 'Heavy' },
  'Suspicious':          { color: '#f43f5e', short: 'Suspicious' },
  'Background Utility':  { color: '#6366f1', short: 'Background' },
  'Productivity':        { color: '#a78bfa', short: 'Productivity' },
  'Optional':            { color: '#64748b', short: 'Optional' },
  'Unknown':             { color: '#334155', short: 'Unknown' },
}

function buildChartData(entries: StartupEntry[]) {
  const counts: Record<string, number> = {}
  for (const e of entries) {
    counts[e.category] = (counts[e.category] ?? 0) + 1
  }
  return Object.entries(counts)
    .filter(([, v]) => v > 0)
    .map(([cat, value]) => ({
      name: CATEGORY_META[cat]?.short ?? cat,
      fullName: cat,
      value,
      color: CATEGORY_META[cat]?.color ?? '#334155',
    }))
    .sort((a, b) => b.value - a.value)
}

interface CenterLabelProps {
  cx: number
  cy: number
  total: number
}
function CenterLabel({ cx, cy, total }: CenterLabelProps) {
  return (
    <text x={cx} y={cy} textAnchor="middle" dominantBaseline="central">
      <tspan
        x={cx}
        dy="-0.4em"
        style={{ fontSize: 22, fontFamily: 'JetBrains Mono', fill: '#e2e8f0', fontWeight: 700 }}
      >
        {total}
      </tspan>
      <tspan
        x={cx}
        dy="1.4em"
        style={{ fontSize: 10, fontFamily: 'JetBrains Mono', fill: '#64748b' }}
      >
        entries
      </tspan>
    </text>
  )
}

export function StartupCategoryChart() {
  const { data, isLoading } = useStartupResults()

  const entries = data?.entries ?? []
  const chartData = buildChartData(entries)
  const total = entries.length

  return (
    <GlowCard className="p-5">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Zap size={14} className="text-indigo-bright" />
          <h3 className="text-sm font-display font-semibold text-ink">Startup Distribution</h3>
        </div>
        <Link
          to="/startup"
          className="flex items-center gap-1 text-xs text-indigo-bright hover:text-indigo transition-colors"
        >
          Details <ArrowRight size={11} />
        </Link>
      </div>

      {isLoading && (
        <div className="h-48 flex items-center justify-center text-ink-subtle text-sm">
          Loading…
        </div>
      )}

      {!isLoading && total === 0 && (
        <div className="h-48 flex items-center justify-center text-ink-subtle text-sm">
          Run startup analysis to see distribution
        </div>
      )}

      {!isLoading && total > 0 && (
        <div className="flex items-center gap-4">
          {/* Donut */}
          <div className="shrink-0" style={{ width: 180, height: 180 }}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={chartData}
                  cx="50%"
                  cy="50%"
                  innerRadius={52}
                  outerRadius={80}
                  dataKey="value"
                  strokeWidth={2}
                  stroke="transparent"
                >
                  {chartData.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} opacity={0.9} />
                  ))}
                </Pie>
                <Tooltip
                  content={({ active, payload }) => {
                    if (!active || !payload?.length) return null
                    const d = payload[0].payload
                    return (
                      <div className="px-2.5 py-1.5 rounded-lg bg-surface border border-indigo/15 text-xs font-mono shadow-xl">
                        <span style={{ color: d.color }}>{d.fullName}</span>
                        <span className="text-ink-subtle ml-2">{d.value}</span>
                      </div>
                    )
                  }}
                />
                {/* Center label rendered as custom label */}
                <text x="50%" y="50%" textAnchor="middle" dominantBaseline="central">
                  <tspan
                    x="50%"
                    dy="-0.4em"
                    style={{
                      fontSize: 22,
                      fontFamily: 'JetBrains Mono',
                      fill: '#e2e8f0',
                      fontWeight: 700,
                    }}
                  >
                    {total}
                  </tspan>
                  <tspan
                    x="50%"
                    dy="1.5em"
                    style={{ fontSize: 10, fontFamily: 'JetBrains Mono', fill: '#64748b' }}
                  >
                    entries
                  </tspan>
                </text>
              </PieChart>
            </ResponsiveContainer>
          </div>

          {/* Legend */}
          <div className="flex-1 grid grid-cols-2 gap-x-4 gap-y-2">
            {chartData.map((d) => (
              <div key={d.name} className="flex items-center gap-1.5 min-w-0">
                <span
                  className="w-2 h-2 rounded-full shrink-0"
                  style={{ background: d.color }}
                />
                <span className="text-[11px] text-ink-subtle truncate">{d.fullName}</span>
                <span
                  className="text-[11px] font-mono ml-auto shrink-0"
                  style={{ color: d.color }}
                >
                  {d.value}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </GlowCard>
  )
}
