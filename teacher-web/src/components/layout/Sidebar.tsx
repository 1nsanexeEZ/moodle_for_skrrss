import { NavLink } from "react-router"

import { Logo } from "@/components/Logo"
import { useMe } from "@/features/auth/api"
import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import { useLabLaunches } from "@/features/labs/api"
import { AUTHORS } from "@/lib/authors"
import { cn } from "@/lib/utils"

import { NAV_FOOTER, NAV_SECTIONS, type NavItem } from "./navigation"

function SidebarLink({
  item,
  count,
  onNavigate,
}: {
  item: NavItem
  /** Счётчик справа от пункта (например, идущие практические занятия). */
  count?: number
  onNavigate?: () => void
}) {
  const Icon = item.icon
  return (
    <NavLink
      to={item.to}
      end={item.end}
      onClick={onNavigate}
      className={({ isActive }) =>
        cn(
          "group flex h-[38px] items-center gap-3 rounded-[11px] px-3 text-sm transition-[color,background-color,box-shadow] duration-150 ease-soft",
          isActive
            ? "bg-linear-to-b from-nav-active-from to-nav-active-to font-semibold text-nav-active-foreground shadow-nav-active"
            : "font-medium text-sidebar-foreground/80 hover:bg-sidebar-accent/70 hover:text-sidebar-foreground",
        )
      }
    >
      <Icon className="size-[18px] shrink-0 opacity-80 transition-transform duration-150 ease-soft group-aria-[current=page]:opacity-100 motion-safe:group-hover:translate-x-0.5 motion-safe:group-aria-[current=page]:translate-x-0" />
      <span className="truncate">{item.label}</span>
      {item.soon ? (
        <span className="ml-auto rounded-full bg-muted px-1.5 py-px text-[10px] font-semibold tracking-wide text-muted-foreground uppercase">
          скоро
        </span>
      ) : count ? (
        <span
          className="ml-auto flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-accent px-1.5 text-[11px] font-bold text-accent-foreground tabular group-aria-[current=page]:bg-white/20 group-aria-[current=page]:text-nav-active-foreground"
          aria-label={`идёт: ${count}`}
        >
          {count}
        </span>
      ) : null}
    </NavLink>
  )
}

export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { discipline } = useDiscipline()
  const { data: me } = useMe()
  // Тот же запрос, что и на странице занятий: кэш общий, отдельной нагрузки на сервер нет.
  const { data: launches } = useLabLaunches()
  const activeLaunches = launches?.filter((launch) => launch.status === "active").length ?? 0
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center px-5">
        <Logo subtitle="Кабинет преподавателя" markClassName="rounded-[9px] shadow-logo" />
      </div>

      <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
        {NAV_SECTIONS.map((section) => (
          <div key={section.title} className="space-y-0.5">
            <div className="px-3 pb-1 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
              {section.title}
            </div>
            {section.items
              .filter((item) => !item.discipline || item.discipline === discipline)
              .map((item) => (
                <SidebarLink
                  key={item.to}
                  item={item}
                  count={item.to === "/labs" ? activeLaunches : undefined}
                  onNavigate={onNavigate}
                />
              ))}
          </div>
        ))}
      </nav>

      <div className="space-y-0.5 px-3 pb-3">
        {NAV_FOOTER.filter((item) => !item.adminOnly || me?.is_admin).map((item) => (
          <SidebarLink key={item.to} item={item} onNavigate={onNavigate} />
        ))}
      </div>

      <div className="mx-3 mb-3 rounded-2xl bg-muted/60 p-3 shadow-[inset_0_0_0_1px_var(--sidebar-border)]">
        <div className="mb-2 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
          Разработчики
        </div>
        <ul className="space-y-1.5">
          {AUTHORS.map((author) => (
            <li key={author.name} className="flex items-center gap-2 text-xs">
              <span className="flex size-6 items-center justify-center rounded-full bg-brand-night text-[10px] font-bold text-aurora-mint">
                {author.initials}
              </span>
              <span className="font-medium">{author.name}</span>
              <span className="ml-auto text-muted-foreground">{author.group}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

export function Sidebar() {
  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 border-r border-sidebar-border bg-sidebar lg:block">
      <SidebarContent />
    </aside>
  )
}
