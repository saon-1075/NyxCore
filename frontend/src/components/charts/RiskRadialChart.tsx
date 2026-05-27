import { RadialBarChart, RadialBar, Legend, ResponsiveContainer, Tooltip } from 'recharts'
import type { RiskDistribution } from '@/types'

interface RiskRadialChartProps {
  data: RiskDistribution
}

export function RiskRadialChart({ data }: RiskRadialChartProps) {
  const total = data.low + data.medium + data.high + data.critical || 1

  const chartData = [
    { name: 'Critical', value: Math.round((data.critical / total) * 100), fill: '#f43f5e' },
    { name: 'High', value: Math.round((data.high / total) * 100), fill: '#f59e0b' },
    { name: 'Medium', value: Math.round((data.medium / total) * 100), fill: '#6366f1' },
    { name: 'Low', value: Math.round((data.low / total) * 100), fill: '#10b981' },
  ]

  return (
    <ResponsiveContainer width="100%" height={220}>
      <RadialBarChart
        cx="50%"
        cy="50%"
        innerRadius="30%"
        outerRadius="90%"
        data={chartData}
        startAngle={90}
        endAngle={-270}
      >
        <RadialBar
          background={{ fill: 'rgba(99,102,241,0.05)' }}
          dataKey="value"
          cornerRadius={4}
        />
        <Legend
          iconSize={8}
          layout="vertical"
          verticalAlign="middle"
          align="right"
          wrapperStyle={{ fontSize: 11, fontFamily: 'JetBrains Mono', color: '#94a3b8' }}
        />
        <Tooltip formatter={(v: number) => [`${v}%`, 'Share']} />
      </RadialBarChart>
    </ResponsiveContainer>
  )
}
