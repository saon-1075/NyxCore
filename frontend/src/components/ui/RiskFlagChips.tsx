import { useState } from 'react'

interface Props {
  flags: string[]
  maxVisible?: number
}

export function RiskFlagChips({ flags, maxVisible = 3 }: Props) {
  const [expanded, setExpanded] = useState(false)
  if (!flags.length) return null

  const visible = expanded ? flags : flags.slice(0, maxVisible)
  const overflow = flags.length - maxVisible

  return (
    <div className="flex flex-wrap gap-1 mt-1">
      {visible.map((f) => (
        <span
          key={f}
          className="px-1.5 py-0.5 rounded text-[9px] font-medium bg-amber-500/10 text-amber-300 border border-amber-500/20 leading-none"
        >
          {f}
        </span>
      ))}
      {!expanded && overflow > 0 && (
        <button
          onClick={(e) => { e.stopPropagation(); setExpanded(true) }}
          className="px-1.5 py-0.5 rounded text-[9px] font-medium bg-surface-raised text-ink-subtle hover:text-ink border border-indigo/15 transition-colors leading-none"
        >
          +{overflow} more
        </button>
      )}
    </div>
  )
}
