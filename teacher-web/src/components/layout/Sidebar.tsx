import { NavLink } from "react-router"

import { Logo } from "@/components/Logo"
import { useMe } from "@/features/auth/api"
import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import { AUTHORS } from "@/lib/authors"
import { cn } from "@/lib/utils"

import { NAV_FOOTER, NAV_SECTIONS, type NavItem } from "./navigation"

function SidebarLink({ item, onNavigate }: { item: NavItem; onNavigate?: () => void }) {
  const Icon = item.icon
  return (
    <NavLink
      to={item.to}
      end={item.end}
      onClick={onNavigate}
      className={({ isActive }) =>
        cn(
          "group flex h-9 items-center gap-3 rounded-lg px-3 text-sm font-medium transition-colors",
          isActive
            ? "bg-sidebar-accent text-sidebar-accent-foreground"
            : "text-sidebar-foreground/75 hover:bg-sidebar-accent/60 hover:text-sidebar-foreground",
        )
      }
    >
      <Icon className="size-[18px] shrink-0 opacity-80 group-aria-[current=page]:opacity-100" />
      <span className="truncate">{item.label}</span>
      {item.soon && (
        <span className="ml-auto rounded-full bg-muted px-1.5 py-px text-[10px] font-semibold tracking-wide text-muted-foreground uppercase">
          скоро
        </span>
      )}
    </NavLink>
  )
}

export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { discipline } = useDiscipline()
  const { data: me } = useMe()
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center px-5">
        <Logo subtitle="Кабинет преподавателя" />
      </div>

      <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
        {NAV_SECTIONS.map((section) => (
          <div key={section.title} className="space-y-1">
            <div className="px-3 pb-1 text-[11px] font-semibold tracking-wider text-muted-foreground/80 uppercase">
              {section.title}
            </div>
            {section.items
              .filter((item) => !item.discipline || item.discipline === discipline)
              .map((item) => (
                <SidebarLink key={item.to} item={item} onNavigate={onNavigate} />
              ))}
          </div>
        ))}
      </nav>

      <div className="space-y-1 px-3 pb-3">
        {NAV_FOOTER.filter((item) => !item.adminOnly || me?.is_admin).map((item) => (
          <SidebarLink key={item.to} item={item} onNavigate={onNavigate} />
        ))}
      </div>

      <div className="mx-3 mb-3 rounded-xl border border-sidebar-border p-3">
        <div className="mb-2 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
          Разработчики
        </div>
        <ul className="space-y-1.5">
          {AUTHORS.map((author) => (
            <li key={author.name} className="flex items-center gap-2 text-xs">
              <span className="flex size-6 items-center justify-center rounded-full bg-primary/10 text-[10px] font-bold text-primary">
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
