import {
  ArrowRight,
  BookOpen,
  CalendarRange,
  ClipboardList,
  FileSpreadsheet,
  FlaskConical,
  GraduationCap,
  MonitorPlay,
  Plus,
  Star,
  Users,
  UsersRound,
  type LucideIcon,
} from "lucide-react"
import { useState } from "react"
import { Link, useNavigate } from "react-router"

import { GradeBadge } from "@/components/GradeBadge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useMe } from "@/features/auth/api"
import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { GroupFormDialog } from "@/features/groups/GroupFormDialog"
import { formatAverage, formatDateTime, greeting, polite } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useDashboardSummary } from "./api"

function StatCard({
  icon: Icon,
  label,
  value,
  hint,
  tone,
}: {
  icon: LucideIcon
  label: string
  value: React.ReactNode
  hint?: string
  tone: string
}) {
  return (
    <div className="rounded-2xl border bg-card p-5 shadow-xs">
      <div className="flex items-center justify-between">
        <span className="text-sm text-muted-foreground">{label}</span>
        <span className={cn("flex size-9 items-center justify-center rounded-xl", tone)}>
          <Icon className="size-[18px]" />
        </span>
      </div>
      <div className="mt-3 text-3xl font-semibold tracking-tight tabular">{value}</div>
      {hint && <div className="mt-1 text-xs text-muted-foreground">{hint}</div>}
    </div>
  )
}

const ROADMAP: { icon: LucideIcon; title: string; text: string }[] = [
  {
    icon: ClipboardList,
    title: "Тесты",
    text: "Редактор с картинками, один или несколько ответов, оценка 2–5",
  },
  {
    icon: MonitorPlay,
    title: "Монитор теста",
    text: "Кто пишет, кто сдал, кто пытался списать — в реальном времени",
  },
  {
    icon: FlaskConical,
    title: "Практические занятия",
    text: "Студент вводит измеренную частоту или КСВ — система сразу проверяет с допуском",
  },
  {
    icon: CalendarRange,
    title: "Планы пар",
    text: "Пара как набор практических занятий с живым дашбордом",
  },
  { icon: BookOpen, title: "Журнал", text: "Все оценки группы в одной таблице и выгрузка в Excel" },
]

export function DashboardPage() {
  const { data: me } = useMe()
  const summary = useDashboardSummary()
  const navigate = useNavigate()
  const [creatingGroup, setCreatingGroup] = useState(false)
  const data = summary.data

  const { discipline } = useDiscipline()

  return (
    <>
      <div className="mb-8">
        <p className="text-sm text-muted-foreground">
          {new Intl.DateTimeFormat("ru-RU", {
            weekday: "long",
            day: "numeric",
            month: "long",
          }).format(new Date())}
        </p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight sm:text-[28px]">
          {greeting()}
          {me ? `, ${polite(me.full_name)}` : ""}!
        </h1>
        <p className="mt-2 flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
          Работа в дисциплине <DisciplineTag discipline={discipline} />
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {summary.isPending ? (
          Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-32 rounded-2xl" />)
        ) : (
          <>
            <StatCard
              icon={UsersRound}
              label="Группы"
              value={data?.groups ?? 0}
              tone="bg-accent text-accent-foreground"
            />
            <StatCard
              icon={Users}
              label="Студенты"
              value={data?.students ?? 0}
              tone="bg-grade-4/12 text-grade-4"
            />
            <StatCard
              icon={GraduationCap}
              label="Оценок выставлено"
              value={data?.grades ?? 0}
              tone="bg-grade-5/12 text-grade-5"
            />
            <StatCard
              icon={Star}
              label="Средний балл"
              value={formatAverage(data?.average_grade)}
              hint="по всем группам"
              tone="bg-grade-3/15 text-grade-3"
            />
          </>
        )}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section className="rounded-2xl border bg-card shadow-xs">
          <div className="flex items-center justify-between border-b px-5 py-4">
            <h2 className="font-semibold">Последние оценки</h2>
            <Button variant="ghost" size="sm" asChild>
              <Link to="/groups">
                Все группы
                <ArrowRight />
              </Link>
            </Button>
          </div>
          {summary.isPending ? (
            <div className="space-y-3 p-5">
              {Array.from({ length: 3 }, (_, i) => (
                <Skeleton key={i} className="h-10" />
              ))}
            </div>
          ) : !data?.recent_grades.length ? (
            <div className="px-5 py-12 text-center text-sm text-muted-foreground">
              Оценок пока нет. Они появятся здесь после тестов, практических занятий или выставления
              вручную.
            </div>
          ) : (
            <ul className="divide-y">
              {data.recent_grades.map((grade) => (
                <li key={grade.id}>
                  <Link
                    to={`/students/${grade.student_id}`}
                    className="flex items-center gap-4 px-5 py-3 transition-colors hover:bg-muted/50"
                  >
                    <GradeBadge value={grade.value} size="sm" />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium">{grade.student_name}</div>
                      <div className="truncate text-xs text-muted-foreground">
                        {grade.title} · гр. {grade.group_name}
                      </div>
                    </div>
                    <span className="shrink-0 text-xs text-muted-foreground">
                      {formatDateTime(grade.created_at)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <div className="space-y-6">
          <section className="rounded-2xl border bg-card p-5 shadow-xs">
            <h2 className="mb-4 font-semibold">Быстрые действия</h2>
            <div className="grid gap-2">
              <Button
                variant="outline"
                className="justify-start"
                onClick={() => setCreatingGroup(true)}
              >
                <Plus />
                Создать группу
              </Button>
              <Button variant="outline" className="justify-start" asChild>
                <Link to="/groups">
                  <FileSpreadsheet />
                  Импортировать список студентов
                </Link>
              </Button>
            </div>
          </section>

          <section className="rounded-2xl border border-dashed p-5">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="font-semibold">Скоро в Heimdall</h2>
              <span className="rounded-full bg-accent px-2 py-0.5 text-[11px] font-medium text-accent-foreground">
                в разработке
              </span>
            </div>
            <ul className="space-y-3.5">
              {ROADMAP.map(({ icon: Icon, title, text }) => (
                <li key={title} className="flex gap-3">
                  <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
                    <Icon className="size-4" />
                  </span>
                  <div>
                    <div className="text-sm font-medium">{title}</div>
                    <div className="text-xs text-muted-foreground">{text}</div>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        </div>
      </div>

      <GroupFormDialog
        open={creatingGroup}
        onOpenChange={setCreatingGroup}
        onCreated={(group) => navigate(`/groups/${group.id}`)}
      />
    </>
  )
}
