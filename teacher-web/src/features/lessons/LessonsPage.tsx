import { CalendarRange, Plus } from "lucide-react"
import { Link } from "react-router"

import { EmptyState } from "@/components/EmptyState"
import { PageHeader } from "@/components/PageHeader"
import { RowChevron } from "@/components/RowChevron"
import { InlineLoader } from "@/components/StatusScreens"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { hintModeLabel } from "@/features/labs/hintModes"
import { formatDateTime, pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useLessons } from "./api"

export function LessonsPage() {
  const { data: lessons, isPending } = useLessons()
  return (
    <>
      <PageHeader
        title="Практические занятия"
        description="Пара из нескольких РМ: перед каждым РМ тест-допуск, затем работа на РМ и оценка, потом смена мест по кругу. За занятие у обучающегося несколько оценок."
        actions={
          <Button asChild>
            <Link to="/plans/new">
              <Plus />
              Запланировать практическое занятие
            </Link>
          </Button>
        }
      />
      {isPending ? (
        <InlineLoader />
      ) : !lessons?.length ? (
        <EmptyState
          icon={CalendarRange}
          title="Практических занятий пока не было"
          description="Выберите группу, РМ и тесты по ним, рассадите обучающихся — и начинайте."
          actions={
            <Button asChild>
              <Link to="/plans/new">
                <Plus />
                Запланировать практическое занятие
              </Link>
            </Button>
          }
        />
      ) : (
        <div className="space-y-2">
          {lessons.map((lesson) => {
            const active = lesson.status === "active"
            return (
              <Link
                key={lesson.id}
                to={`/plans/${lesson.id}`}
                className="group flex lift items-center gap-4 rounded-2xl bg-card p-4 shadow-card"
              >
                <span
                  className={cn(
                    "flex size-10 shrink-0 items-center justify-center rounded-xl",
                    active ? "bg-success/12 text-success" : "bg-muted text-muted-foreground",
                  )}
                >
                  <CalendarRange className="size-5" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-semibold">
                    Группа {lesson.group_name} · {lesson.rm_titles.join(", ")}
                  </span>
                  <span className="mt-0.5 block text-xs text-muted-foreground">
                    {formatDateTime(lesson.started_at)} ·{" "}
                    {pluralize(lesson.student_count, [
                      "обучающийся",
                      "обучающегося",
                      "обучающихся",
                    ])}{" "}
                    · {hintModeLabel(lesson.hint_mode)}
                  </span>
                </span>
                <span className="hidden text-right text-sm font-medium sm:block">
                  Смена {lesson.current_round}
                </span>
                <Badge
                  className={cn(
                    active && "bg-success/12 text-success ring-1 ring-success/25 ring-inset",
                  )}
                  variant={active ? "secondary" : "outline"}
                >
                  {active ? "Идёт" : "Завершено"}
                </Badge>
                <RowChevron className="-ml-2" />
              </Link>
            )
          })}
        </div>
      )}
    </>
  )
}
