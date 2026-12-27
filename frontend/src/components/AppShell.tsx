import {
  CalendarCheck,
  CalendarDays,
  Eye,
  Ellipsis,
  FolderSearch,
  Info,
  LayoutDashboard,
  ListVideo,
  Settings,
} from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, useLocation } from 'react-router'
import { A2Credit } from './A2Credit'
import { ErrorBoundary } from './ErrorBoundary'
import { Logo } from './Logo'

const NAV = [
  { to: '/', key: 'nav.dashboard', icon: LayoutDashboard },
  { to: '/series', key: 'nav.series', icon: ListVideo },
  { to: '/watch', key: 'nav.watch', icon: Eye },
  { to: '/calendar', key: 'nav.calendar', icon: CalendarDays },
  { to: '/events', key: 'nav.events', icon: CalendarCheck },
  { to: '/library', key: 'nav.library', icon: FolderSearch },
  { to: '/settings', key: 'nav.settings', icon: Settings },
  // On phones the bottom bar has no room for it; the header links it instead.
  { to: '/about', key: 'nav.about', icon: Info, wideOnly: true },
] as const

function linkClass({ isActive }: { isActive: boolean }) {
  const base =
    'flex flex-col items-center gap-1 px-0.5 text-xs min-[900px]:flex-row min-[900px]:gap-3 ' +
    'min-[900px]:rounded-card min-[900px]:px-3 min-[900px]:py-2 min-[900px]:text-sm'
  return isActive
    ? `${base} text-accent min-[900px]:bg-surface min-[900px]:text-ink`
    : `${base} text-muted hover:text-ink`
}

function Wordmark() {
  return (
    <span className="font-display text-lg font-bold tracking-tight">
      Final<span className="text-muted">arr</span>
    </span>
  )
}

/** Left rail from 900 px, bottom tabs below; the A2 credit sits in every footer. */
export function AppShell({ children }: { children: ReactNode }) {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  return (
    <div className="min-h-screen min-[900px]:flex">
      <aside className="min-[900px]:flex min-[900px]:w-60 min-[900px]:shrink-0 min-[900px]:flex-col min-[900px]:border-r min-[900px]:border-line min-[900px]:p-4">
        <div className="mb-8 hidden items-center gap-3 px-1 min-[900px]:flex">
          <Logo />
          <Wordmark />
        </div>
        <nav
          aria-label={t('nav.label')}
          className="fixed inset-x-0 bottom-0 z-10 flex justify-around border-t border-line bg-bg py-2 min-[900px]:static min-[900px]:flex-col min-[900px]:justify-start min-[900px]:gap-1 min-[900px]:border-0 min-[900px]:bg-transparent min-[900px]:py-0"
        >
          {NAV.map(({ to, key, icon: Icon, ...item }, index) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/' || to === '/settings' || to === '/about'}
              className={(state) =>
                `${linkClass(state)}${index >= 4 || 'wideOnly' in item ? ' max-[899px]:hidden' : ''}`
              }
            >
              <Icon size={18} aria-hidden="true" />
              {t(key)}
            </NavLink>
          ))}
          <details key={pathname} className="relative min-[900px]:hidden">
            <summary className="flex cursor-pointer list-none flex-col items-center gap-1 text-xs text-muted">
              <Ellipsis size={18} />
              {t('view.more')}
            </summary>
            <div className="absolute right-0 bottom-full mb-3 grid min-w-44 gap-1 rounded-card border border-line bg-surface p-2 shadow-lg">
              {NAV.slice(4, 7).map(({ to, key, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={(e) => e.currentTarget.closest('details')?.removeAttribute('open')}
                  className="flex items-center gap-2 rounded-control p-3 text-sm hover:bg-bg aria-[current=page]:text-accent"
                >
                  <Icon size={16} />
                  {t(key)}
                </NavLink>
              ))}
            </div>
          </details>
        </nav>
      </aside>
      <div className="flex min-h-screen min-w-0 flex-1 flex-col pb-20 min-[900px]:pb-0">
        <header className="flex items-center gap-3 border-b border-line px-4 py-3 min-[900px]:hidden">
          <Logo size={28} />
          <Wordmark />
          <Link
            to="/about"
            aria-label={t('nav.about')}
            className="ml-auto text-muted hover:text-ink"
          >
            <Info size={20} aria-hidden="true" />
          </Link>
        </header>
        <main className="w-full min-w-0 flex-1 px-4 py-8 min-[900px]:px-8 min-[1600px]:px-12">
          <ErrorBoundary key={pathname}>{children}</ErrorBoundary>
        </main>
        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-line px-4 py-4 min-[900px]:px-8">
          <A2Credit />
        </footer>
      </div>
    </div>
  )
}
