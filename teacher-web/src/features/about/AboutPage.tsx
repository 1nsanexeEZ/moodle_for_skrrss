import { Code2, Database, MonitorSmartphone, Server } from "lucide-react"

import { LogoMark } from "@/components/Logo"
import { PageHeader } from "@/components/PageHeader"
import { useServerHealth } from "@/features/dashboard/api"
import { AUTHORS, APP_VERSION } from "@/lib/authors"

const STACK = [
  { icon: Server, title: "Сервер", text: "Python · FastAPI · SQLAlchemy" },
  { icon: Database, title: "База данных", text: "PostgreSQL" },
  { icon: Code2, title: "Кабинет преподавателя", text: "React · TypeScript · Tailwind CSS" },
  { icon: MonitorSmartphone, title: "Приложение студента", text: "Python · Qt (PySide6)" },
]

export function AboutPage() {
  const health = useServerHealth()

  return (
    <>
      <PageHeader title="О платформе" />

      <section className="relative overflow-hidden rounded-3xl border bg-[oklch(0.28_0.12_277)] p-8 text-white sm:p-10">
        <div
          className="absolute inset-0 opacity-70"
          style={{
            backgroundImage:
              "radial-gradient(40rem 25rem at 0% 0%, oklch(0.55 0.22 277 / 0.9), transparent 60%), radial-gradient(35rem 25rem at 100% 100%, oklch(0.55 0.2 300 / 0.7), transparent 60%)",
          }}
        />
        <div className="relative flex flex-col gap-6 sm:flex-row sm:items-center">
          <LogoMark className="size-16 shadow-xl shadow-black/25" />
          <div>
            <h2 className="text-3xl font-semibold tracking-tight">Easy2</h2>
            <p className="mt-1 max-w-xl text-white/75">
              Платформа для тестирования студентов и проведения лабораторных работ: честные тесты с
              защитой от списывания, живой контроль занятий и журнал оценок.
            </p>
            <p className="mt-3 text-sm text-white/60">
              Кабинет {APP_VERSION}
              {health.data && ` · сервер ${health.data.version}`}
            </p>
          </div>
        </div>
      </section>

      <h2 className="mt-10 mb-4 text-lg font-semibold">Создатели платформы</h2>
      <div className="grid gap-4 sm:grid-cols-2">
        {AUTHORS.map((author) => (
          <div
            key={author.name}
            className="flex items-center gap-4 rounded-2xl border bg-card p-5 shadow-xs"
          >
            <span className="flex size-14 items-center justify-center rounded-2xl bg-primary text-lg font-semibold text-primary-foreground">
              {author.initials}
            </span>
            <div>
              <div className="text-lg font-semibold">{author.name}</div>
              <div className="text-sm text-muted-foreground">
                Группа {author.group.replace("gr", "")}
              </div>
            </div>
          </div>
        ))}
      </div>

      <h2 className="mt-10 mb-4 text-lg font-semibold">Технологии</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {STACK.map(({ icon: Icon, title, text }) => (
          <div key={title} className="rounded-2xl border bg-card p-5 shadow-xs">
            <span className="flex size-10 items-center justify-center rounded-xl bg-accent text-accent-foreground">
              <Icon className="size-5" />
            </span>
            <div className="mt-3 font-medium">{title}</div>
            <div className="mt-0.5 text-sm text-muted-foreground">{text}</div>
          </div>
        ))}
      </div>
    </>
  )
}
