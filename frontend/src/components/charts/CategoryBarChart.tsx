import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts'
import type { CategoryBreakdown } from '@/types'

const PALETTE = ['#6366f1', '#7c3aed', '#22d3ee', '#10b981', '#f59e0b', '#f43f5e', '#818cf8']

interface CategoryBarChartProps {
  data: CategoryBreakdown[]
}

export function CategoryBarChart({ data }: CategoryBarChartProps) {
  const sorted = [...data].sort((a, b) => b.file_count - a.file_count).slice(0, 8)

  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={sorted} margin={{ top: 4, right: 8, left: 0, bottom: 4 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="rgba(99,102,241,0.06)" />
        <XAxis
          dataKey="category"
          tick={{ fill: '#64748b', fontSize: 11, fontFamily: 'JetBrains Mono' }}
          axisLine={false}
          tickLine={false}
        />
        <YAxis
          tickFormatter={(v) => v.toLocaleString()}
          tick={{ fill: '#64748b', fontSize: 10, fontFamily: 'JetBrains Mono' }}
          axisLine={false}
          tickLine={false}
          width={55}
        />
        <Tooltip
          formatter={(v: number) => [v.toLocaleString(), 'Files']}
          cursor={{ fill: 'rgba(99,102,241,0.06)' }}
        />
        <Bar dataKey="file_count" radius={[4, 4, 0, 0]}>
          {sorted.map((_, i) => (
            <Cell key={i} fill={PALETTE[i % PALETTE.length]} fillOpacity={0.85} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}
