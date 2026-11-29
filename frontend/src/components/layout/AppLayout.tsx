import { useEffect, useRef, useState } from 'react'
import { Link, Outlet, useLocation, useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import { BookOpen, Flame, House, Layers, PenLine } from 'lucide-react'
import { api } from '@/api'
import type { Role } from '@/types'
import { useAuth } from '@/context/AuthContext'
import { ADMIN_TABS, parseAdminTab } from '@/lib/adminTabs'
import { homePath, roleLabel } from '@/lib/role'
import { HeaderSearch } from './HeaderSearch'
import { cn } from '@/lib/cn'

interface NavItem {
  to: string
  label: string
  icon: typeof House
  active: boolean
}

const STUDENT_NAV = [
  { to: '/learn', label: 'Trang chủ', icon: House, end: true },
  { to: '/idioms', label: 'Tra cứu', icon: BookOpen, end: false },
  { to: '/practice', label: 'Luyện viết', icon: PenLine, end: false },
  { to: '/sets', label: 'Bộ thẻ', icon: Layers, end: false },
]

function useNavItems(role: Role | undefined): NavItem[] {
  const { pathname } = useLocation()
  const [params] = useSearchParams()
  if (role === 'admin') {
    const current = parseAdminTab(params.get('tab'))
    return ADMIN_TABS.map(({ tab, label, icon }) => ({
      to: `/admin?tab=${tab}`,
      label,
      icon,
      active: pathname === '/admin' && current === tab,
    }))
  }
  return STUDENT_NAV.map(({ to, label, icon, end }) => ({
    to,
    label,
    icon,
    active: end ? pathname === to : pathname === to || pathname.startsWith(`${to}/`),
  }))
}

function StreakCounter() {
  const { data } = useQuery({ queryKey: ['progress'], queryFn: api.progress.summary, meta: { tag: 'PROGRESS' } })
  if (!data) return null
  return (
    <Link
      to="/learn"
      title={`${data.streak} ngày học liên tiếp`}
      className={cn('flex items-center gap-1 text-sm font-semibold tabular-nums', data.todayCount ? 'text-orange-600' : 'text-stone-400')}
    >
      <Flame className="size-4" fill={data.todayCount ? 'currentColor' : 'none'} />
      {data.streak}
    </Link>
  )
}

function UserMenu() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const location = useLocation()

  useEffect(() => setOpen(false), [location.pathname])
  useEffect(() => {
    if (!open) return
    const close = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [open])

  if (!user) return null
  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-label="Tài khoản"
        className="flex size-8 items-center justify-center rounded-full bg-stone-200 text-sm font-semibold text-stone-700 hover:bg-stone-300"
      >
        {user.name.trim().charAt(0).toUpperCase()}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-60 rounded-md border border-stone-200 bg-white py-1 text-sm shadow-lg">
          <div className="border-b border-stone-100 px-3 py-2">
            <div className="truncate font-medium text-stone-900">{user.name}</div>
            <div className="text-xs break-all text-stone-500">
              {roleLabel(user.role)} · {user.email}
            </div>
          </div>
          <Link to="/profile" className="block px-3 py-2 text-stone-700 hover:bg-stone-50">
            Hồ sơ
          </Link>
          <button onClick={logout} className="w-full px-3 py-2 text-left text-stone-700 hover:bg-stone-50">
            Đăng xuất
          </button>
        </div>
      )}
    </div>
  )
}

export function AppLayout() {
  const { user } = useAuth()
  const nav = useNavItems(user?.role)

  return (
    <div className="min-h-dvh">
      <header className="sticky top-0 z-30 border-b border-stone-200 bg-white">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-4">
          <Link to={homePath(user?.role)} className="flex items-baseline gap-2">
            <span className="text-lg font-bold tracking-tight text-brand-700">VIVID</span>
            <span className="hidden text-sm text-stone-500 sm:inline">Thành ngữ Việt</span>
          </Link>
          <nav className="hidden h-full items-stretch gap-5 md:flex">
            {nav.map(({ to, label, active }) => (
              <Link
                key={to}
                to={to}
                aria-current={active ? 'page' : undefined}
                className={cn(
                  'flex items-center border-b-2 text-sm transition-colors',
                  active ? 'border-brand-600 font-medium text-stone-900' : 'border-transparent text-stone-600 hover:text-stone-900',
                )}
              >
                {label}
              </Link>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-4">
            {user?.role !== 'admin' && <HeaderSearch />}
            {user?.role === 'student' && <StreakCounter />}
            <UserMenu />
          </div>
        </div>
      </header>


      <main className="mx-auto max-w-6xl px-4 pt-6 pb-24 md:pt-8 md:pb-12">
        <Outlet />
      </main>

      <nav
        className="fixed inset-x-0 bottom-0 z-30 grid border-t border-stone-200 bg-white pb-[env(safe-area-inset-bottom)] md:hidden"
        style={{ gridTemplateColumns: `repeat(${nav.length}, minmax(0, 1fr))` }}
      >
        {nav.map(({ to, label, icon: Icon, active }) => (
          <Link
            key={to}
            to={to}
            aria-current={active ? 'page' : undefined}
            className={cn('flex flex-col items-center gap-0.5 py-2 text-[10px]', active ? 'font-semibold text-brand-700' : 'text-stone-500')}
          >
            <Icon className="size-5" />
            {label}
          </Link>
        ))}
      </nav>
    </div>
  )
}
