import { NavLink } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  LayoutDashboard,
  Search,
  AlertTriangle,
  Copy,
  Archive,
  Clock,
  BarChart3,
  Rocket,
  Bot,
} from 'lucide-react'
import { cn } from '@/lib/utils'

const NAV = [
  { label: 'Dashboard', path: '/', icon: LayoutDashboard },
  { label: 'Scan Results', path: '/scans', icon: Search },
  { label: 'Suspicious Files', path: '/suspicious', icon: AlertTriangle },
  { label: 'Duplicates', path: '/duplicates', icon: Copy },
  { label: 'Quarantine', path: '/quarantine', icon: Archive },
  { label: 'Scheduler', path: '/scheduler', icon: Clock },
  { label: 'Startup', path: '/startup', icon: Rocket },
  { label: 'Analytics', path: '/analytics', icon: BarChart3 },
]

const AI_NAV = { label: 'NyxCore AI', path: '/ai', icon: Bot }

function FlowerIcon({ size = 28 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 100 100"
      xmlns="http://www.w3.org/2000/svg"
    >
      <rect width="100" height="100" fill="#000000" rx="8" />
      <defs>
        <g id="sc-petal">
          <ellipse cx="0" cy="-22" rx="2"   ry="2"/>
          <ellipse cx="0" cy="-21" rx="3"   ry="4"/>
          <ellipse cx="0" cy="-20" rx="4"   ry="6"/>
          <ellipse cx="0" cy="-19" rx="5"   ry="8"/>
          <ellipse cx="0" cy="-18" rx="6"   ry="10"/>
          <ellipse cx="0" cy="-17" rx="7"   ry="12"/>
          <ellipse cx="0" cy="-16" rx="8"   ry="14"/>
          <ellipse cx="0" cy="-15" rx="9"   ry="16"/>
          <ellipse cx="0" cy="-14" rx="10"  ry="18"/>
          <ellipse cx="0" cy="-13" rx="11"  ry="20"/>
          <ellipse cx="0" cy="-12" rx="12"  ry="22"/>
          <ellipse cx="0" cy="-11" rx="13"  ry="23"/>
          <ellipse cx="0" cy="-10" rx="14"  ry="24"/>
          <ellipse cx="0" cy="-9.5" rx="15" ry="25"/>
          <ellipse cx="0" cy="-9"   rx="16" ry="26"/>
          <ellipse cx="0" cy="-8.5" rx="17" ry="27"/>
          <ellipse cx="0" cy="-8"   rx="18" ry="27.5"/>
        </g>
      </defs>
      <g transform="translate(50,50)" stroke="white" strokeWidth="0.45" fill="none" strokeOpacity="0.88">
        <use href="#sc-petal" transform="rotate(0)"/>
        <use href="#sc-petal" transform="rotate(72)"/>
        <use href="#sc-petal" transform="rotate(144)"/>
        <use href="#sc-petal" transform="rotate(216)"/>
        <use href="#sc-petal" transform="rotate(288)"/>
        <polygon points="0,-9 -7.8,4.5 7.8,4.5" strokeWidth="0.7"/>
      </g>
    </svg>
  )
}

export function Sidebar() {
  return (
    <aside className="w-56 shrink-0 flex flex-col h-screen bg-sidebar-surface border-r border-white/6 py-5 px-3">
      {/* Logo */}
      <div className="flex items-center gap-2.5 px-2 mb-8">
        <div className="w-7 h-7 rounded-lg overflow-hidden shrink-0">
          <FlowerIcon size={28} />
        </div>
        <div>
          <p className="text-sm font-display font-semibold text-ink leading-none tracking-wider">NyxCore</p>
          <p className="text-[10px] text-ink-faint mt-0.5 tracking-widest uppercase">Disk AI</p>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 space-y-0.5 overflow-y-auto scrollbar-thin">
        <p className="section-label px-3 mb-2">Navigation</p>
        {NAV.map(({ label, path, icon: Icon }) => (
          <NavLink
            key={path}
            to={path}
            end={path === '/'}
            className={({ isActive }) =>
              cn('nav-item', isActive && 'nav-item-active')
            }
          >
            {({ isActive }) => (
              <>
                <Icon size={15} className={isActive ? 'text-white' : ''} />
                {label}
                {isActive && (
                  <motion.div
                    layoutId="nav-indicator"
                    className="ml-auto w-1 h-3 rounded-full bg-white/60"
                    transition={{ type: 'spring', stiffness: 400, damping: 30 }}
                  />
                )}
              </>
            )}
          </NavLink>
        ))}

        {/* AI section */}
        <div className="pt-3 mt-2 border-t border-white/6">
          <p className="section-label px-3 mb-2">Intelligence</p>
          <NavLink
            to={AI_NAV.path}
            className={({ isActive }) => cn('nav-item', isActive && 'nav-item-active')}
          >
            {({ isActive }) => (
              <>
                <AI_NAV.icon size={15} className={isActive ? 'text-white' : ''} />
                {AI_NAV.label}
                {isActive && (
                  <motion.div
                    layoutId="nav-indicator"
                    className="ml-auto w-1 h-3 rounded-full bg-white/60"
                    transition={{ type: 'spring', stiffness: 400, damping: 30 }}
                  />
                )}
              </>
            )}
          </NavLink>
        </div>
      </nav>

      {/* Footer */}
      <div className="px-3 pt-3 border-t border-white/6">
        <p className="text-[10px] text-ink-faint">v0.1.0-alpha</p>
      </div>
    </aside>
  )
}
