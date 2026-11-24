import {
  BookOpen,
  BookText,
  CalendarRange,
  ClipboardList,
  FlaskConical,
  Info,
  LayoutDashboard,
  Network,
  SatelliteDish,
  Settings,
  ShieldCheck,
  Users,
  type LucideIcon,
} from "lucide-react"

import type { DisciplineKey } from "@/features/disciplines/disciplines"

export type NavItem = {
  to: string
  label: string
  icon: LucideIcon
  /** Раздел ещё в разработке — показываем с пометкой «скоро». */
  soon?: boolean
  end?: boolean
  /** Пункт нужен только в этой дисциплине. */
  discipline?: DisciplineKey
  /** Пункт только для администратора. */
  adminOnly?: boolean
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
      { to: "/tests", label: "Тесты", icon: ClipboardList },
      { to: "/labs", label: "Рабочие места", icon: FlaskConical },
      { to: "/modems", label: "Модемы", icon: SatelliteDish, discipline: "skrrss" },
      { to: "/network", label: "Сеть обучающихся", icon: Network },
      { to: "/materials", label: "Методички", icon: BookText },
      { to: "/plans", label: "Практические занятия", icon: CalendarRange, discipline: "skrrss" },
      { to: "/gradebook", label: "Журнал", icon: BookOpen, soon: true },
    ],
  },
]

export const NAV_FOOTER: NavItem[] = [
  { to: "/settings", label: "Настройки", icon: Settings },
  { to: "/admin", label: "Администрирование", icon: ShieldCheck, adminOnly: true },
  { to: "/about", label: "О платформе", icon: Info },
]
