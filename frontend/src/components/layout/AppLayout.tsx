import {
  BarChart3,
  Bell,
  Bot,
  BriefcaseBusiness,
  FileText,
  Gauge,
  KanbanSquare,
  Mail,
  Menu,
  MessageSquareText,
  Moon,
  Settings,
  Sparkles,
  Sun,
  Target,
  UserRound,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import { useTheme } from '@/hooks/theme'
import { useNotifications } from '@/lib/queries'
import { cn } from '@/lib/utils'

export const NAV = [
  { to: '/', label: 'Dashboard', icon: Gauge },
  { to: '/jobs', label: 'Job Discovery', icon: BriefcaseBusiness },
  { to: '/matches', label: 'Job Matches', icon: Target },
  { to: '/applications', label: 'Application Tracker', icon: KanbanSquare },
  { to: '/resumes', label: 'Resume Manager', icon: FileText },
  { to: '/tailoring', label: 'AI Resume Tailoring', icon: Sparkles },
  { to: '/cover-letters', label: 'Cover Letters', icon: Mail },
  { to: '/answers', label: 'Question Assistant', icon: MessageSquareText },
  { to: '/automation', label: 'Automation Center', icon: Bot },
  { to: '/notifications', label: 'Notifications', icon: Bell },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/profile', label: 'Candidate Profile', icon: UserRound },
  { to: '/settings', label: 'Settings', icon: Settings },
] as const

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { data } = useNotifications({ unread_only: true, page_size: 1 })
  const unread = data?.unread ?? 0
  return (
    <nav aria-label="Main" className="flex h-full flex-col gap-1 p-3">
      <div className="mb-4 flex items-center gap-2 px-2 pt-1">
        <img src="/favicon.svg" alt="" className="size-7" />
        <span className="text-lg font-semibold tracking-tight">ApplyFlow</span>
      </div>
      {NAV.map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          end={to === '/'}
          onClick={onNavigate}
          className={({ isActive }) =>
            cn(
              'flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground',
              isActive && 'bg-accent text-accent-foreground',
            )
          }
        >
          <Icon className="size-4" />
          <span className="flex-1">{label}</span>
          {to === '/notifications' && unread > 0 && (
            <span className="rounded-full bg-primary px-1.5 text-xs text-primary-foreground" aria-label={`${unread} unread`}>
              {unread}
            </span>
          )}
        </NavLink>
      ))}
      <p className="mt-auto px-3 pt-4 text-xs text-muted-foreground">Personal edition · data stays on your server</p>
    </nav>
  )
}

export function AppLayout() {
  const { theme, toggle } = useTheme()
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const current = NAV.find((n) => (n.to === '/' ? location.pathname === '/' : location.pathname.startsWith(n.to)))
  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 border-r bg-card lg:block">
        <Sidebar />
      </aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 bg-card shadow-xl">
            <Button variant="ghost" size="icon" className="absolute right-2 top-2" onClick={() => setOpen(false)} aria-label="Close menu">
              <X />
            </Button>
            <Sidebar onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center gap-3 border-b bg-card/70 px-4 backdrop-blur">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu />
          </Button>
          <span className="text-sm font-medium text-muted-foreground">{current?.label ?? 'ApplyFlow'}</span>
          <div className="ml-auto flex items-center gap-1">
            <Button variant="ghost" size="icon" onClick={toggle} aria-label={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}>
              {theme === 'dark' ? <Sun /> : <Moon />}
            </Button>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-7xl p-4 sm:p-6">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
