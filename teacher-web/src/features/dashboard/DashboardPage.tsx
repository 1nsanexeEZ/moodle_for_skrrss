import {
  ArrowRight,
  BookOpen,
  CalendarRange,
  ClipboardList,
  FileSpreadsheet,
  FlaskConical,
  GraduationCap,
  MonitorPlay,
  Play,
  Plus,
  Star,
  Users,
  UsersRound,
  type LucideIcon,
} from "lucide-react"
import { useState } from "react"
import { Link, useNavigate } from "react-router"

import { GradeBadge } from "@/components/GradeBadge"
import { RowChevron } from "@/components/RowChevron"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useMe } from "@/features/auth/api"
import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { GroupFormDialog } from "@/features/groups/GroupFormDialog"
import { formatAverage, formatDateTime, greeting, polite } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useDashboardSummary } from "./api"

/** Шаг «волны» появления карточек со статистикой. */
const RISE_STEP_MS = 80

function StatCard({
  icon: Icon,
  label,
  value,
  hint,
  tone,
  index,
}: {
  icon: LucideIcon
  label: string
  value: React.ReactNode
  hint?: string
  tone: string
  /** Порядковый номер карточки — задаёт задержку появления. */
  index: number
}) {
  return (
    <div
      className="lift animate-rise rounded-[18px] bg-card px-5 py-[18px] shadow-raised motion-reduce:animate-none"
      style={{ animationDelay: `${index * RISE_STEP_MS}ms` }}
    >
      <div className="flex items-center gap-2.5">
        <span
          className={cn(
            "flex size-[34px] shrink-0 items-center justify-center rounded-[11px]",
            tone,
          )}
        >
          <Icon className="size-[18px]" />
        </span>
        <span className="text-sm font-medium text-muted-foreground">{label}</span>
      </div>
      <div className="mt-2.5 flex flex-wrap items-baseline gap-x-2">
        <span className="text-[32px] leading-tight font-semibold tracking-tight tabular">
          {value}
        </span>
        {hint && <span className="text-xs text-muted-foreground">{hint}</span>}
      </div>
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
      {/* Ночное небо с северным сиянием; карточки статистики наезжают на его нижний край */}
      <section className="relative isolate overflow-hidden rounded-3xl bg-brand-night px-6 pt-7 pb-[84px] text-on-night shadow-hero sm:px-8">
        <div aria-hidden className="pointer-events-none absolute -inset-10 -z-10 aurora-glow" />
        <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 star-field" />
        <div className="flex flex-wrap items-end justify-between gap-5">
          <div className="flex flex-col gap-1.5">
            <p className="text-sm text-on-night-muted">
              {new Intl.DateTimeFormat("ru-RU", {
                weekday: "long",
                day: "numeric",
                month: "long",
              }).format(new Date())}
            </p>
            <h1 className="text-2xl font-semibold tracking-tight sm:text-[32px]">
              {greeting()}
              {me ? `, ${polite(me.full_name)}` : ""}!
            </h1>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-on-night-soft">
              Работа в дисциплине{" "}
              <DisciplineTag
                discipline={discipline}
                className="border-transparent bg-aurora-mint/15 text-aurora-mint ring-1 ring-aurora-mint/35 ring-inset"
              />
            </p>
          </div>
          <Button
            asChild
            className="h-[42px] rounded-xl bg-aurora-mint bg-none px-[18px] text-aurora-mint-foreground shadow-mint-glow hover:shadow-mint-glow has-[>svg]:px-[18px]"
          >
            <Link to="/labs">
              <Play className="fill-current" />
              Запустить занятие
            </Link>
          </Button>
        </div>
      </section>

      <div className="relative mx-2 -mt-[60px] grid gap-4 sm:mx-4 sm:grid-cols-2 lg:grid-cols-4">
        {summary.isPending ? (
          Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-[106px] rounded-[18px] shadow-raised" />
          ))
        ) : (
          <>
            <StatCard
              icon={UsersRound}
              label="Группы"
              value={data?.groups ?? 0}
              tone="bg-accent text-accent-foreground"
              index={0}
            />
            <StatCard
              icon={Users}
              label="Студенты"
              value={data?.students ?? 0}
              tone="bg-grade-4/12 text-grade-4-ink"
              index={1}
            />
            <StatCard
              icon={GraduationCap}
              label="Оценок выставлено"
              value={data?.grades ?? 0}
              tone="bg-grade-5/12 text-grade-5-ink"
              index={2}
            />
            <StatCard
              icon={Star}
              label="Средний балл"
              value={formatAverage(data?.average_grade)}
              hint="по всем группам"
              tone="bg-grade-3/18 text-grade-3-ink"
              index={3}
            />
          </>
        )}
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section className="overflow-hidden rounded-[20px] bg-card shadow-card">
          <div className="flex items-center justify-between px-5 py-4">
            <h2 className="font-semibold">Последние оценки</h2>
            <Button variant="secondary" size="sm" className="rounded-full" asChild>
              <Link to="/groups">
                Все группы
                <ArrowRight />
              </Link>
            </Button>
          </div>
          {summary.isPending ? (
            <div className="space-y-3 border-t border-border/60 p-5">
              {Array.from({ length: 3 }, (_, i) => (
                <Skeleton key={i} className="h-10" />
              ))}
            </div>
          ) : !data?.recent_grades.length ? (
            <div className="border-t border-border/60 px-5 py-12 text-center text-sm text-muted-foreground">
              Оценок пока нет. Они появятся здесь после тестов, практических занятий или выставления
              вручную.
            </div>
          ) : (
            <ul className="divide-y divide-border/60 border-t border-border/60">
              {data.recent_grades.map((grade) => (
                <li key={grade.id}>
                  <Link
                    to={`/students/${grade.student_id}`}
                    className="group flex items-center gap-3.5 px-5 py-[11px] transition-colors duration-150 outline-none hover:bg-accent/40 focus-visible:bg-accent/40"
                  >
                    <GradeBadge value={grade.value} />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium">{grade.student_name}</div>
                      <div className="truncate text-xs text-muted-foreground">
                        {grade.title} · гр. {grade.group_name}
                      </div>
                    </div>
                    <span className="shrink-0 text-xs text-muted-foreground">
                      {formatDateTime(grade.created_at)}
                    </span>
                    <RowChevron className="-ml-1.5" />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>

        <div className="space-y-6">
          <section className="rounded-[20px] bg-card p-5 shadow-card">
            <h2 className="mb-3.5 font-semibold">Быстрые действия</h2>
            <div className="grid gap-2.5">
              <Button
                className="h-10 justify-start rounded-xl"
                onClick={() => setCreatingGroup(true)}
              >
                <Plus />
                Создать группу
              </Button>
              <Button variant="secondary" className="h-10 justify-start rounded-xl" asChild>
                <Link to="/groups">
                  <FileSpreadsheet />
                  Импортировать список студентов
                </Link>
              </Button>
            </div>
          </section>

          <section className="rounded-[20px] bg-card p-5 shadow-card">
            <div className="mb-4 flex items-center justify-between gap-2">
              <h2 className="font-semibold">Скоро в Heimdall</h2>
              <span className="rounded-full bg-brand-night px-2.5 py-0.5 text-[11px] font-semibold text-aurora-mint">
                в разработке
              </span>
            </div>
            <ul className="space-y-3.5">
              {ROADMAP.map(({ icon: Icon, title, text }) => (
                <li key={title} className="flex gap-3">
                  <span className="flex size-[34px] shrink-0 items-center justify-center rounded-[11px] bg-muted text-foreground/70">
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
