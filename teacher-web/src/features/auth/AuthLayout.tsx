import { Activity, GraduationCap, ShieldCheck } from "lucide-react"
import type { ReactNode } from "react"

import { AuthorsCredit } from "@/components/AuthorsCredit"
import { Logo, LogoMark } from "@/components/Logo"
import { ThemeToggle } from "@/components/layout/ThemeToggle"
import { AUTHORS } from "@/lib/authors"

const FEATURES = [
  {
    icon: ShieldCheck,
    title: "Честные тесты",
    text: "Приложение студента блокирует систему и сразу сообщает о попытке списать.",
  },
  {
    icon: Activity,
    title: "Всё видно вживую",
    text: "Ответы на тестах и значения в лабораторных появляются у вас на экране мгновенно.",
  },
  {
    icon: GraduationCap,
    title: "Журнал группы",
    text: "Оценки 2–5 за тесты, лабораторные и вручную — в одном месте.",
  },
]

export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-svh lg:grid-cols-[1.05fr_1fr]">
      <aside className="relative hidden overflow-hidden bg-[oklch(0.28_0.12_277)] text-white lg:flex lg:flex-col">
        <div
          className="absolute inset-0 opacity-60"
          style={{
            backgroundImage:
              "radial-gradient(60rem 40rem at 0% 0%, oklch(0.55 0.22 277 / 0.85), transparent 60%), radial-gradient(50rem 40rem at 100% 100%, oklch(0.55 0.2 300 / 0.7), transparent 60%)",
          }}
        />
        <div
          className="absolute inset-0 opacity-[0.12]"
          style={{
            backgroundImage: "radial-gradient(white 1px, transparent 1px)",
            backgroundSize: "22px 22px",
          }}
        />
        <div className="relative flex flex-1 flex-col justify-between p-12">
          <div className="flex items-center gap-3">
            <LogoMark className="size-10 shadow-lg shadow-black/20" />
            <div>
              <div className="text-lg font-semibold">Easy2</div>
              <div className="text-sm text-white/70">Кабинет преподавателя</div>
            </div>
          </div>

          <div className="max-w-md space-y-8">
            <h2 className="text-4xl leading-tight font-semibold tracking-tight text-balance">
              Тесты и лабораторные — без списывания и бумажек
            </h2>
            <ul className="space-y-5">
              {FEATURES.map(({ icon: Icon, title, text }) => (
                <li key={title} className="flex gap-4">
                  <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-white/12 ring-1 ring-white/15">
                    <Icon className="size-5" />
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
                  className="flex size-8 items-center justify-center rounded-full bg-white/15 text-xs font-semibold ring-2 ring-[oklch(0.33_0.13_277)]"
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
