import { useEffect, useRef } from 'react'
import { animate } from 'framer-motion'
import { cn } from '@/lib/utils'

interface AnimatedCounterProps {
  value: number
  className?: string
  format?: (v: number) => string
  duration?: number
}

export function AnimatedCounter({
  value,
  className,
  format = (v) => Math.round(v).toLocaleString(),
  duration = 1,
}: AnimatedCounterProps) {
  const ref = useRef<HTMLSpanElement>(null)
  const prevRef = useRef(0)

  useEffect(() => {
    const from = prevRef.current
    prevRef.current = value
    if (!ref.current) return
    const ctrl = animate(from, value, {
      duration,
      ease: 'easeOut',
      onUpdate: (v) => {
        if (ref.current) ref.current.textContent = format(v)
      },
    })
    return () => ctrl.stop()
  }, [value, duration, format])

  return (
    <span ref={ref} className={cn(className)}>
      {format(value)}
    </span>
  )
}
