import { BookOpen, Eye, RadioTower } from "lucide-react"
import type { ReactNode } from "react"

import { AuthorsCredit } from "@/components/AuthorsCredit"
import { Logo, LogoMark } from "@/components/Logo"
import { ThemeToggle } from "@/components/layout/ThemeToggle"
import { APP_NAME, AUTHORS } from "@/lib/authors"

const FEATURES = [
  {
    icon: Eye,
    title: "Видит каждого",
    text: "Приложение студента блокирует систему и сразу сообщает о попытке списать.",
  },
  {
    icon: RadioTower,
    title: "Всё в эфире",
    text: "Ответы на тестах и значения на практических занятиях появляются у вас на экране мгновенно.",
  },
  {
    icon: BookOpen,
    title: "Журнал группы",
    text: "Оценки 2–5 за тесты, практические занятия и вручную — в одном месте.",
  },
]

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-svh lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden overflow-hidden brand-sky text-white lg:flex lg:flex-col">
        <div className="absolute inset-0 radio-rings" />
        <div className="relative flex flex-1 flex-col justify-between p-12">
          <div className="flex items-center gap-3">
            <LogoMark className="size-11 shadow-lg shadow-black/30" />
            <div>
              <div className="text-lg font-semibold tracking-tight">{APP_NAME}</div>
              <div className="text-sm text-white/70">Платформа для занятий по радиосвязи</div>
            </div>
          </div>

          <div className="max-w-md space-y-8">
            <div className="space-y-3">
              <h2 className="text-4xl leading-tight font-semibold tracking-tight text-balance">
                Страж на каждом занятии по радиосвязи
              </h2>
              <p className="text-white/70">
                Как Хеймдалль, который слышит, как растёт трава, — тесты без списывания,
                практические занятия с автопроверкой и все оценки под рукой.
              </p>
            </div>
            <ul className="space-y-5">
              {FEATURES.map(({ icon: Icon, title, text }) => (
                <li key={title} className="flex gap-4">
                  <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-white/10 ring-1 ring-white/15 backdrop-blur-sm">
                    <Icon className="size-5 text-[#7af0de]" />
                  </span>
                  <div>
                    <div className="font-medium">{title}</div>
                    <div className="text-sm text-white/70">{text}</div>
                  </div>
                </li>
              ))}
            </ul>
          </div>

          <div className="flex items-center gap-3 text-sm text-white/75">
            <div className="flex -space-x-2">
              {AUTHORS.map((a) => (
                <span
                  key={a.name}
                  className="flex size-8 items-center justify-center rounded-full bg-white/15 text-xs font-semibold ring-2 ring-brand-night"
                >
                  {a.initials}
                </span>
              ))}
            </div>
            <span>Разработано: {AUTHORS.map((a) => `${a.name} ${a.group}`).join(" & ")}</span>
          </div>
        </div>
      </aside>

      <main className="relative flex flex-col">
        <div className="flex items-center justify-between p-4 sm:p-6">
          <Logo className="lg:invisible" />
          <ThemeToggle />
        </div>
        <div className="flex flex-1 items-center justify-center px-4 pb-10 sm:px-6">
          <div className="w-full max-w-sm">{children}</div>
        </div>
        <AuthorsCredit className="p-6 text-center lg:hidden" />
      </main>
    </div>
  )
}
