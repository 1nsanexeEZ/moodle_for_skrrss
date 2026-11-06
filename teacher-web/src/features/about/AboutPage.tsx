import {
  Code2,
  Database,
  Ear,
  Eye,
  MonitorSmartphone,
  RadioTower,
  ScrollText,
  Server,
} from "lucide-react"

import { LogoMark } from "@/components/Logo"
import { PageHeader } from "@/components/PageHeader"
import { useServerHealth } from "@/features/dashboard/api"
import { APP_NAME, APP_VERSION, AUTHORS } from "@/lib/authors"

const MYTH = [
  {
    icon: Ear,
    myth: "Слышит, как растёт трава",
    meaning: "Приём",
    text: "Сервер получает ответы и измеренные значения от каждого студента в реальном времени.",
  },
  {
    icon: RadioTower,
    myth: "Рог Гьяллархорн слышен во всех девяти мирах",
    meaning: "Передача",
    text: "Тесты, задания практических занятий и команды преподавателя расходятся по всей аудитории.",
  },
  {
    icon: Eye,
    myth: "Видит на сотни вёрст днём и ночью",
    meaning: "Контроль",
    text: "Приложение студента замечает попытку списать и сразу сообщает преподавателю.",
  },
  {
    icon: ScrollText,
    myth: "Учил людей рунам",
    meaning: "Учёба",
    text: "Журнал оценок, автопроверка практических занятий и тесты по радиосвязи в одном месте.",
  },
]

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

      <section className="relative overflow-hidden rounded-3xl border brand-sky p-8 text-white sm:p-10">
        <div className="absolute inset-0 radio-rings" />
        <div className="relative flex flex-col gap-6 sm:flex-row sm:items-center">
          <LogoMark className="size-16 shadow-xl shadow-black/30" />
          <div>
            <h2 className="text-3xl font-semibold tracking-tight">{APP_NAME}</h2>
            <p className="mt-1 max-w-xl text-white/75">
              Платформа для занятий по радиосвязи: тесты с защитой от списывания, практические
              занятия с автоматической проверкой значений и журнал оценок группы.
            </p>
            <p className="mt-3 text-sm text-white/60">
              Кабинет {APP_VERSION}
              {health.data && ` · сервер ${health.data.version}`}
            </p>
          </div>
        </div>
      </section>

      <h2 className="mt-10 mb-1 text-lg font-semibold">Почему Heimdall</h2>
      <p className="mb-4 max-w-3xl text-sm text-muted-foreground">
        Хеймдалль — страж богов в скандинавской мифологии, хранитель моста Биврёст. Всё, чем он
        знаменит, — это про связь и внимательность, поэтому платформа для радиосвязи носит его имя.
        Знак платформы — руна ᚺ («H» старшего футарка), у которой правая стойка стала антенной.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        {MYTH.map(({ icon: Icon, myth, meaning, text }) => (
          <div key={meaning} className="flex gap-4 rounded-2xl border bg-card p-5 shadow-xs">
            <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-foreground">
              <Icon className="size-5" />
            </span>
            <div>
              <div className="text-xs font-semibold tracking-wider text-primary uppercase">
                {meaning}
              </div>
              <div className="mt-0.5 font-medium">{myth}</div>
              <div className="mt-1 text-sm text-muted-foreground">{text}</div>
            </div>
          </div>
        ))}
      </div>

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
