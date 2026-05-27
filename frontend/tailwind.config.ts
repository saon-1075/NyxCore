import type { Config } from 'tailwindcss'

const config: Config = {
  darkMode: 'class',
  content: ['./src/**/*.{ts,tsx}', './index.html'],
  theme: {
    extend: {
      colors: {
        void: '#000000',
        surface: {
          DEFAULT: '#080808',
          raised: '#111111',
          overlay: '#1a1a1a',
        },
        ink: {
          DEFAULT: '#ffffff',
          muted: '#a0aec0',
          subtle: '#718096',
          faint: '#4a5568',
        },
        indigo: {
          DEFAULT: '#6b7280',
          bright: '#d1d5db',
          dim: '#374151',
          900: '#111827',
        },
        violet: {
          DEFAULT: '#6b7280',
          bright: '#d1d5db',
          dim: '#374151',
          900: '#111827',
        },
        cyan: {
          DEFAULT: '#9ca3af',
          bright: '#e5e7eb',
          dim: '#4b5563',
          900: '#1f2937',
        },
        emerald: {
          DEFAULT: '#10b981',
          bright: '#34d399',
          dim: '#059669',
        },
        amber: {
          DEFAULT: '#f59e0b',
          bright: '#fbbf24',
          dim: '#d97706',
        },
        crimson: {
          DEFAULT: '#f43f5e',
          bright: '#fb7185',
          dim: '#e11d48',
        },
      },
      fontFamily: {
        sans: ['Rajdhani', 'system-ui', 'sans-serif'],
        display: ['Orbitron', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
      backgroundImage: {
        'grid-void': `
          linear-gradient(rgba(255,255,255,0.03) 1px, transparent 1px),
          linear-gradient(90deg, rgba(255,255,255,0.03) 1px, transparent 1px)
        `,
        'card-surface': 'linear-gradient(135deg, rgba(20,20,20,0.97) 0%, rgba(10,10,10,0.99) 100%)',
        'sidebar-surface': 'linear-gradient(180deg, #0a0a0a 0%, #050505 100%)',
        'indigo-glow': 'radial-gradient(ellipse at center, rgba(255,255,255,0.06) 0%, transparent 70%)',
        'header-gradient': 'linear-gradient(90deg, #6b7280 0%, #9ca3af 50%, #d1d5db 100%)',
      },
      backgroundSize: {
        grid: '40px 40px',
      },
      boxShadow: {
        'glow-sm': '0 0 12px rgba(255,255,255,0.08)',
        'glow-md': '0 0 24px rgba(255,255,255,0.1), 0 0 48px rgba(255,255,255,0.04)',
        'glow-lg': '0 0 40px rgba(255,255,255,0.12), 0 0 80px rgba(255,255,255,0.05)',
        'glow-cyan': '0 0 20px rgba(255,255,255,0.1), 0 0 40px rgba(255,255,255,0.04)',
        'glow-crimson': '0 0 20px rgba(244,63,94,0.3), 0 0 40px rgba(244,63,94,0.1)',
        'glow-amber': '0 0 20px rgba(245,158,11,0.3), 0 0 40px rgba(245,158,11,0.1)',
        'glow-emerald': '0 0 20px rgba(16,185,129,0.3), 0 0 40px rgba(16,185,129,0.1)',
        card: '0 4px 24px rgba(0,0,0,0.5), inset 0 1px 0 rgba(255,255,255,0.04)',
        'card-hover': '0 8px 40px rgba(0,0,0,0.7), inset 0 1px 0 rgba(255,255,255,0.06), 0 0 0 1px rgba(255,255,255,0.15)',
      },
      animation: {
        'pulse-slow': 'pulse 3s ease-in-out infinite',
        'spin-slow': 'spin 6s linear infinite',
        shimmer: 'shimmer 2.5s linear infinite',
        float: 'float 6s ease-in-out infinite',
        'scan-sweep': 'scanSweep 2s ease-in-out infinite',
        'border-glow': 'borderGlow 3s ease-in-out infinite alternate',
      },
      keyframes: {
        shimmer: {
          '0%': { backgroundPosition: '-200% center' },
          '100%': { backgroundPosition: '200% center' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0px)' },
          '50%': { transform: 'translateY(-8px)' },
        },
        scanSweep: {
          '0%': { opacity: '0', transform: 'scaleX(0)' },
          '50%': { opacity: '1', transform: 'scaleX(1)' },
          '100%': { opacity: '0', transform: 'scaleX(0)' },
        },
        borderGlow: {
          '0%': { boxShadow: '0 0 5px rgba(255,255,255,0.08), inset 0 0 5px rgba(255,255,255,0.02)' },
          '100%': { boxShadow: '0 0 20px rgba(255,255,255,0.15), inset 0 0 10px rgba(255,255,255,0.04)' },
        },
      },
      opacity: {
        '4':  '0.04',
        '8':  '0.08',
        '12': '0.12',
      },
      borderRadius: {
        '2xl': '1rem',
        '3xl': '1.5rem',
      },
    },
  },
  plugins: [],
}

export default config
