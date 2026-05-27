import { useState, useRef, useEffect } from 'react'
import { Bell, Cpu, Activity, HardDrive, X, CheckCheck } from 'lucide-react'
import { useAlerts, useDismissAlert, useDismissAllAlerts } from '@/hooks/useAlerts'
import type { DiskAlert } from '@/api/alerts'

function formatBytes(bytes: number): string {
  if (bytes >= 1e12) return `${(bytes / 1e12).toFixed(1)} TB`
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} GB`
  if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} MB`
  return `${(bytes / 1e3).toFixed(0)} KB`
}

function AlertRow({ alert }: { alert: DiskAlert }) {
  const dismiss = useDismissAlert()
  return (
    <div className="flex items-start gap-2 p-3 rounded-lg bg-surface/80 border border-white/5">
      <HardDrive size={14} className="text-amber-400 shrink-0 mt-0.5" />
      <div className="flex-1 min-w-0">
        <p className="text-xs font-medium text-ink truncate">{alert.path}</p>
        <p className="text-xs text-ink-subtle mt-0.5">
          {alert.usage_pct}% used · {formatBytes(alert.free_bytes)} free
        </p>
        <p className="text-xs text-amber-400/80 mt-0.5">
          Threshold: {alert.threshold_pct}%
        </p>
      </div>
      <button
        onClick={() => dismiss.mutate(alert.id)}
        className="p-0.5 rounded hover:bg-white/10 transition-colors shrink-0"
        title="Dismiss"
      >
        <X size={12} className="text-ink-subtle" />
      </button>
    </div>
  )
}

export function Topbar() {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const { data } = useAlerts()
  const dismissAll = useDismissAllAlerts()

  const activeCount = data?.active_count ?? 0
  const alerts = data?.alerts ?? []

  useEffect(() => {
    function handleClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false)
      }
    }
    if (open) document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [open])

  return (
    <header className="h-12 shrink-0 flex items-center justify-between px-6 border-b border-indigo/8 bg-surface/60 backdrop-blur-sm">
      <div className="flex items-center gap-2">
        <Activity size={12} className="text-emerald animate-pulse" />
        <span className="text-xs text-ink-subtle font-mono">System nominal</span>
      </div>

      <div className="flex items-center gap-3">
        <div className="flex items-center gap-1.5 text-ink-subtle">
          <Cpu size={12} />
          <span className="text-xs font-mono">API</span>
          <span className="w-1.5 h-1.5 rounded-full bg-emerald animate-pulse" />
        </div>

        {/* Alert bell */}
        <div className="relative" ref={ref}>
          <button
            onClick={() => setOpen((v) => !v)}
            className="relative p-1.5 rounded-lg hover:bg-indigo/10 transition-colors"
          >
            <Bell size={14} className={activeCount > 0 ? 'text-amber-400' : 'text-ink-subtle'} />
            {activeCount > 0 && (
              <span className="absolute -top-0.5 -right-0.5 min-w-[14px] h-[14px] px-0.5 flex items-center justify-center rounded-full bg-amber-500 text-[9px] font-bold text-black leading-none">
                {activeCount > 9 ? '9+' : activeCount}
              </span>
            )}
          </button>

          {open && (
            <div className="absolute right-0 top-full mt-2 w-72 rounded-xl border border-white/8 bg-surface shadow-xl z-50">
              <div className="flex items-center justify-between px-3 py-2 border-b border-white/5">
                <span className="text-xs font-semibold text-ink">
                  {activeCount > 0 ? `${activeCount} Disk Alert${activeCount > 1 ? 's' : ''}` : 'No Alerts'}
                </span>
                {activeCount > 0 && (
                  <button
                    onClick={() => { dismissAll.mutate(); setOpen(false) }}
                    className="flex items-center gap-1 text-xs text-ink-subtle hover:text-ink transition-colors"
                  >
                    <CheckCheck size={11} />
                    Dismiss all
                  </button>
                )}
              </div>

              <div className="p-2 flex flex-col gap-1.5 max-h-72 overflow-y-auto">
                {alerts.length === 0 ? (
                  <p className="text-xs text-ink-subtle text-center py-4">
                    No disk threshold alerts
                  </p>
                ) : (
                  alerts.map((a) => <AlertRow key={a.id} alert={a} />)
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  )
}
