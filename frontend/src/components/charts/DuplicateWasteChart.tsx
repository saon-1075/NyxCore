import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import { formatBytes } from '@/lib/formatters'
import type { DuplicateGroup } from '@/types'

const COLORS = ['#6366f1', '#7c3aed', '#22d3ee', '#f59e0b', '#f43f5e', '#10b981']

interface DuplicateWasteChartProps {
  groups: DuplicateGroup[]
}

export function DuplicateWasteChart({ groups }: DuplicateWasteChartProps) {
  const top = [...groups].sort((a, b) => b.wasted_bytes - a.wasted_bytes).slice(0, 6)

  const data = top.map((g, i) => ({
    name: `Group ${i + 1}`,
    value: g.wasted_bytes,
    hash: g.hash.slice(0, 8),
  }))

  return (
    <ResponsiveContainer width="100%" height={220}>
      <PieChart>
        <Pie
          data={data}
          cx="50%"
          cy="50%"
          innerRadius={55}
          outerRadius={85}
          paddingAngle={3}
          dataKey="value"
        >
          {data.map((_, i) => (
            <Cell key={i} fill={COLORS[i % COLORS.length]} fillOpacity={0.85} stroke="none" />
          ))}
        </Pie>
        <Tooltip
          formatter={(v: number) => [formatBytes(v), 'Wasted']}
          labelFormatter={(_, p) => `Hash: ${p[0]?.payload?.hash}…`}
        />
        <Legend
          iconSize={8}
          wrapperStyle={{ fontSize: 11, fontFamily: 'JetBrains Mono', color: '#94a3b8' }}
        />
      </PieChart>
    </ResponsiveContainer>
  )
}
