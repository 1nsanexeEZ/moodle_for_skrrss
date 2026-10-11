import {
  BookOpen,
  CalendarRange,
  ClipboardList,
  FlaskConical,
  Info,
  LayoutDashboard,
  Settings,
  Users,
  type LucideIcon,
} from "lucide-react"

export type NavItem = {
  to: string
  label: string
  icon: LucideIcon
  /** Раздел ещё в разработке — показываем с пометкой «скоро». */
  soon?: boolean
  end?: boolean
}

export const NAV_SECTIONS: { title: string; items: NavItem[] }[] = [
  {
    title: "Обзор",
    items: [{ to: "/", label: "Главная", icon: LayoutDashboard, end: true }],
  },
  {
    title: "Учебный процесс",
    items: [
      { to: "/groups", label: "Группы и студенты", icon: Users },
      { to: "/tests", label: "Тесты", icon: ClipboardList, soon: true },
      { to: "/labs", label: "Лабораторные", icon: FlaskConical, soon: true },
      { to: "/plans", label: "Планы пар", icon: CalendarRange, soon: true },
      { to: "/gradebook", label: "Журнал", icon: BookOpen, soon: true },
    ],
  },
]

export const NAV_FOOTER: NavItem[] = [
  { to: "/settings", label: "Настройки", icon: Settings },
  { to: "/about", label: "О платформе", icon: Info },
]
