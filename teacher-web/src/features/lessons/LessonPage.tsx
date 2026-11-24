import {
  ArrowRightLeft,
  ClipboardCheck,
  ExternalLink,
  FlaskConical,
  LoaderCircle,
  Pencil,
  Play,
  Square,
  Trash2,
} from "lucide-react"
import { useState } from "react"
import { Link, useNavigate, useParams } from "react-router"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/ConfirmDialog"
import { GradeBadge } from "@/components/GradeBadge"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { HINT_MODES, hintModeLabel, type HintMode } from "@/features/labs/hintModes"
import { errorText } from "@/lib/api/client"
import { formatDateTime } from "@/lib/format"
import { gradeStyle } from "@/lib/grades"
import { cn } from "@/lib/utils"

import {
  useCloseLesson,
  useDeleteLesson,
  useGradeLessonRm,
  useLesson,
  useNextRound,
  useStartLessonTests,
  useUpdateLesson,
  type Lesson,
  type LessonRoundRm,
  type LessonSeat,
  type Seating,
} from "./api"
import { SeatingEditor } from "./SeatingEditor"

const GRADE_VALUES = [5, 4, 3, 2] as const

const TEST_STATUS: Record<string, string> = {
  in_progress: "пишет",
  locked: "заблокирован",
  submitted: "сдал",
  timed_out: "время вышло",
  annulled: "аннулирован",
}

function rmTitle(lesson: Lesson, labKey: string): string {
  return lesson.rms.find((rm) => rm.lab_key === labKey)?.short_title ?? labKey
}

export function LessonPage() {
  const params = useParams()
  const lessonId = Number(params.lessonId)
  const navigate = useNavigate()
  const { data: lesson, isPending, isError } = useLesson(lessonId)
  const updateLesson = useUpdateLesson(lessonId)
  const startTests = useStartLessonTests(lessonId)
  const nextRound = useNextRound(lessonId)
  const closeLesson = useCloseLesson(lessonId)
  const deleteLesson = useDeleteLesson()
  const [confirm, setConfirm] = useState<"rotate" | "close" | "delete">()
  const [editSeating, setEditSeating] = useState(false)

  if (!Number.isSafeInteger(lessonId) || lessonId <= 0)
    return <p className="text-sm text-destructive">Некорректное практическое занятие.</p>
  if (isPending) return <InlineLoader />
  if (isError || !lesson)
    return <p className="text-sm text-destructive">Практическое занятие не найдено.</p>

  const active = lesson.status === "active"
  const round = lesson.rounds[lesson.rounds.length - 1]
  const roundStarted = round.rms.some((rm) => rm.test_session || rm.launch)
  const testsLeft = round.rms.filter((rm) => {
    const test = lesson.rms.find((item) => item.lab_key === rm.lab_key)?.test_id
    return test && rm.students.length && !rm.test_session
  })
  const nextSeating = lesson.rms
    .map(
      (rm, index) =>
        `${rm.short_title} → ${lesson.rms[(index + 1) % lesson.rms.length].short_title}`,
    )
    .join(", ")

  function setMode(mode: HintMode) {
    updateLesson.mutate(
      { hint_mode: mode },
      {
        onSuccess: () => toast.success(`Режим по умолчанию: ${hintModeLabel(mode)}`),
        onError: (error) => toast.error(errorText(error)),
      },
    )
  }

  return (
    <>
      <PageHeader
        back={{ to: "/plans", label: "К практическим занятиям" }}
        title={`Практическое занятие · группа ${lesson.group_name}`}
        description={`${lesson.rms.map((rm) => rm.short_title).join(", ")} · начато ${formatDateTime(lesson.started_at)}${lesson.ended_at ? ` · завершено ${formatDateTime(lesson.ended_at)}` : ""}`}
        actions={
          active ? (
            <>
              <Button onClick={() => setConfirm("rotate")}>
                <ArrowRightLeft />
                Следующая смена
              </Button>
              <Button variant="outline" onClick={() => setConfirm("close")}>
                <Square />
                Завершить занятие
              </Button>
            </>
          ) : (
            <Button variant="ghost" onClick={() => setConfirm("delete")}>
              <Trash2 />
              Удалить план
            </Button>
          )
        }
      />

      {active && (
        <section className="mb-6 rounded-2xl bg-card p-4 shadow-card">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <h2 className="text-lg font-semibold">Смена {lesson.current_round}</h2>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Сначала тест-допуск к своему РМ, затем работа на РМ и оценка за неё. Следующая
                смена: {nextSeating}.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <label className="flex items-center gap-2 text-xs text-muted-foreground">
                Режим подсказок
                <select
                  className="h-8 rounded-lg border bg-background px-2 text-sm text-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  value={lesson.hint_mode}
                  onChange={(event) => setMode(event.target.value as HintMode)}
                >
                  {HINT_MODES.map((mode) => (
                    <option key={mode.value} value={mode.value}>
                      {mode.label}
                    </option>
                  ))}
                </select>
              </label>
              <Button
                variant="outline"
                size="sm"
                disabled={roundStarted}
                title={roundStarted ? "В смене уже запускали тест или РМ" : undefined}
                onClick={() => setEditSeating(true)}
              >
                <Pencil />
                Рассадка
              </Button>
              <Button
                size="sm"
                disabled={!testsLeft.length || startTests.isPending}
                onClick={() =>
                  startTests.mutate([], {
                    onSuccess: () => toast.success("Тесты-допуски запущены"),
                    onError: (error) => toast.error(errorText(error)),
                  })
                }
              >
                {startTests.isPending ? (
                  <LoaderCircle className="animate-spin" />
                ) : (
                  <ClipboardCheck />
                )}
                Запустить допуски
              </Button>
            </div>
          </div>

          <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {round.rms.map((rm) => (
              <RmCard
                key={rm.lab_key}
                lesson={lesson}
                rm={rm}
                onLaunch={() => navigate(`/labs/setup/${rm.lab_key}?lesson=${lesson.id}`)}
              />
            ))}
          </div>
        </section>
      )}

      <GradesMatrix lesson={lesson} />

      {editSeating && (
        <SeatingDialog
          lesson={lesson}
          pending={updateLesson.isPending}
          onClose={() => setEditSeating(false)}
          onSave={(seating) =>
            updateLesson.mutate(
              { seating },
              {
                onSuccess: () => {
                  toast.success("Рассадка смены сохранена")
                  setEditSeating(false)
                },
                onError: (error) => toast.error(errorText(error)),
              },
            )
          }
        />
      )}

      <ConfirmDialog
        open={confirm === "rotate"}
        onOpenChange={(open) => !open && setConfirm(undefined)}
        title={`Перейти к смене ${lesson.current_round + 1}?`}
        description={`Идущие тесты и РМ смены ${lesson.current_round} завершатся: незаконченные попытки получат оценку. Обучающиеся пересядут: ${nextSeating}. Оценки за РМ прошлой смены можно ставить и после.`}
        confirmLabel="Следующая смена"
        pending={nextRound.isPending}
        onConfirm={() =>
          nextRound.mutate(undefined, {
            onSuccess: (data) => {
              toast.success(`Смена ${data.current_round}`)
              setConfirm(undefined)
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
      <ConfirmDialog
        open={confirm === "close"}
        onOpenChange={(open) => !open && setConfirm(undefined)}
        title="Завершить занятие?"
        description="Идущие тесты и РМ завершатся, незаконченные попытки получат оценку. Оценки за РМ можно будет поставить и после."
        confirmLabel="Завершить"
        destructive
        pending={closeLesson.isPending}
        onConfirm={() =>
          closeLesson.mutate(undefined, {
            onSuccess: () => {
              toast.success("Практическое занятие завершено")
              setConfirm(undefined)
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
      <ConfirmDialog
        open={confirm === "delete"}
        onOpenChange={(open) => !open && setConfirm(undefined)}
        title="Удалить практическое занятие?"
        description="Оценки за тесты и РМ останутся в журнале, пропадёт только эта сводка."
        confirmLabel="Удалить"
        destructive
        pending={deleteLesson.isPending}
        onConfirm={() =>
          deleteLesson.mutate(lesson.id, {
            onSuccess: () => {
              toast.success("Практическое занятие удалено")
              navigate("/plans")
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
    </>
  )
}

function RmCard({
  lesson,
  rm,
  onLaunch,
}: {
  lesson: Lesson
  rm: LessonRoundRm
  onLaunch: () => void
}) {
  const info = lesson.rms.find((item) => item.lab_key === rm.lab_key)
  const session = rm.test_session
  const launch = rm.launch
  return (
    <article className="flex flex-col rounded-2xl border bg-background p-4">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="font-semibold">{info?.short_title}</h3>
          <p className="truncate text-xs text-muted-foreground" title={info?.title}>
            {info?.title}
          </p>
        </div>
        {launch && (
          <Badge
            variant={launch.status === "active" ? "secondary" : "outline"}
            className={cn(
              launch.status === "active" &&
                "bg-success/12 text-success ring-1 ring-success/25 ring-inset",
            )}
          >
            {launch.status === "active" ? hintModeLabel(launch.hint_mode) : "РМ завершено"}
          </Badge>
        )}
      </div>

      <div className="mt-3 flex items-center justify-between gap-2 rounded-lg bg-muted/40 px-2.5 py-1.5 text-xs">
        <span className="flex min-w-0 items-center gap-1.5">
          <ClipboardCheck className="size-3.5 shrink-0 text-muted-foreground" />
          <span className="truncate">
            {info?.test_title ? `Допуск: ${info.test_title}` : "Без допуска"}
          </span>
        </span>
        {session ? (
          <Link
            to={`/tests/sessions/${session.id}`}
            className="shrink-0 font-medium text-primary underline-offset-2 hover:underline"
          >
            {session.status === "open"
              ? `идёт · ${session.finished} из ${session.total}`
              : `завершён · ${session.finished} из ${session.total}`}
          </Link>
        ) : (
          info?.test_id && <span className="shrink-0 text-muted-foreground">не запущен</span>
        )}
      </div>

      <ul className="mt-3 flex-1 space-y-2">
        {rm.students.length ? (
          rm.students.map((seat) => (
            <SeatRow key={seat.student_id} lessonId={lesson.id} seat={seat} launchId={launch?.id} />
          ))
        ) : (
          <li className="text-sm text-muted-foreground">На РМ никого нет.</li>
        )}
      </ul>

      <div className="mt-3 border-t pt-3">
        {launch ? (
          <Button asChild variant="outline" size="sm" className="w-full">
            <Link to={`/labs/launches/${launch.id}`}>
              <ExternalLink />
              {launch.status === "active" ? "Открыть РМ" : "Итоги РМ"}
            </Link>
          </Button>
        ) : (
          <Button size="sm" className="w-full" disabled={!rm.students.length} onClick={onLaunch}>
            <Play />
            Запустить РМ
          </Button>
        )}
      </div>
    </article>
  )
}

function SeatRow({
  lessonId,
  seat,
  launchId,
}: {
  lessonId: number
  seat: LessonSeat
  launchId: number | undefined
}) {
  const grade = useGradeLessonRm(lessonId)
  return (
    <li className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        <span className="min-w-0 truncate text-sm font-medium">{seat.full_name}</span>
        <span className="flex shrink-0 items-center gap-1 text-[11px] text-muted-foreground">
          допуск
          {seat.test_grade != null ? (
            <>
              <GradeBadge value={seat.test_grade} size="sm" />
              <span className={seat.admitted ? "text-success" : "text-destructive"}>
                {seat.admitted ? "допущен" : "не допущен"}
              </span>
            </>
          ) : (
            <span>{seat.test_status ? TEST_STATUS[seat.test_status] : "—"}</span>
          )}
        </span>
      </div>
      {launchId !== undefined && (
        <div className="flex items-center justify-between gap-2">
          <span className="text-[11px] text-muted-foreground">
            За РМ
            {seat.best_percent != null &&
              ` · ${seat.best_percent} %, по проценту ${seat.suggested_grade ?? "—"}`}
          </span>
          <span className="flex gap-1">
            {GRADE_VALUES.map((value) => (
              <button
                key={value}
                type="button"
                disabled={grade.isPending}
                onClick={() =>
                  grade.mutate(
                    { launchId, studentId: seat.student_id, value },
                    { onError: (error) => toast.error(errorText(error)) },
                  )
                }
                className={cn(
                  "size-6 rounded-md text-xs font-bold ring-1 transition-colors ring-inset",
                  seat.lab_grade === value
                    ? gradeStyle(value)
                    : "text-muted-foreground ring-border hover:bg-muted",
                  seat.lab_grade !== value &&
                    seat.suggested_grade === value &&
                    "text-foreground ring-primary/60",
                )}
                aria-pressed={seat.lab_grade === value}
                title={`Оценка ${value} за РМ`}
              >
                {value}
              </button>
            ))}
          </span>
        </div>
      )}
    </li>
  )
}

/** Сводка оценок: обучающиеся по строкам, по каждой смене — тест-допуск и работа на РМ. */
function GradesMatrix({ lesson }: { lesson: Lesson }) {
  const studentIds = [
    ...new Set(
      lesson.rounds.flatMap((round) =>
        round.rms.flatMap((rm) => rm.students.map((s) => s.student_id)),
      ),
    ),
  ]
  const names = new Map(lesson.group_students.map((student) => [student.id, student.full_name]))
  const seatOf = (roundIndex: number, studentId: number) => {
    for (const rm of lesson.rounds[roundIndex].rms) {
      const seat = rm.students.find((item) => item.student_id === studentId)
      if (seat) return { seat, rm }
    }
    return undefined
  }
  return (
    <section className="rounded-2xl bg-card p-4 shadow-card">
      <div className="mb-3 flex items-center gap-2">
        <FlaskConical className="size-4 text-primary" />
        <h2 className="font-semibold">Оценки за занятие</h2>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[560px] text-sm">
          <thead>
            <tr className="text-xs text-muted-foreground">
              <th className="py-2 pr-3 text-left font-medium" rowSpan={2}>
                Обучающийся
              </th>
              {lesson.rounds.map((round) => (
                <th
                  key={round.number}
                  colSpan={2}
                  className={cn(
                    "border-l px-2 py-1 text-center font-medium",
                    round.number === lesson.current_round &&
                      lesson.status === "active" &&
                      "text-primary",
                  )}
                >
                  Смена {round.number}
                </th>
              ))}
            </tr>
            <tr className="text-[11px] text-muted-foreground">
              {lesson.rounds.map((round) => [
                <th key={`${round.number}-t`} className="border-l px-2 pb-2 font-normal">
                  Допуск
                </th>,
                <th key={`${round.number}-r`} className="px-2 pb-2 font-normal">
                  РМ
                </th>,
              ])}
            </tr>
          </thead>
          <tbody className="divide-y">
            {studentIds.map((studentId) => (
              <tr key={studentId}>
                <td className="py-2 pr-3 font-medium">
                  {names.get(studentId) ?? "Обучающийся удалён"}
                </td>
                {lesson.rounds.map((round, index) => {
                  const place = seatOf(index, studentId)
                  if (!place)
                    return [
                      <td
                        key={`${round.number}-t`}
                        className="border-l px-2 text-center text-xs text-muted-foreground"
                        colSpan={2}
                      >
                        не участвовал
                      </td>,
                    ]
                  return [
                    <td key={`${round.number}-t`} className="border-l px-2 py-1.5 text-center">
                      <span className="block text-[10px] text-muted-foreground">
                        {rmTitle(lesson, place.rm.lab_key)}
                      </span>
                      <GradeBadge value={place.seat.test_grade} size="sm" />
                    </td>,
                    <td key={`${round.number}-r`} className="px-2 py-1.5 text-center">
                      <span className="block text-[10px] text-muted-foreground">&nbsp;</span>
                      <GradeBadge value={place.seat.lab_grade} size="sm" />
                    </td>,
                  ]
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs text-muted-foreground">
        Оценки за допуски и РМ попадают в журнал обучающегося: допуск — с названием теста, РМ — с
        названием рабочего места.
      </p>
    </section>
  )
}

function SeatingDialog({
  lesson,
  pending,
  onClose,
  onSave,
}: {
  lesson: Lesson
  pending: boolean
  onClose: () => void
  onSave: (seating: Seating) => void
}) {
  const round = lesson.rounds[lesson.rounds.length - 1]
  const [seating, setSeating] = useState<Seating>(() =>
    Object.fromEntries(round.rms.map((rm) => [rm.lab_key, rm.students.map((s) => s.student_id)])),
  )
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Рассадка смены {lesson.current_round}</DialogTitle>
          <DialogDescription>
            Поменять можно, пока в смене не запускали ни тест, ни РМ.
          </DialogDescription>
        </DialogHeader>
        <div className="max-h-[60vh] overflow-y-auto">
          <SeatingEditor
            rms={lesson.rms.map((rm) => ({ key: rm.lab_key, short: rm.short_title }))}
            students={lesson.group_students}
            seating={seating}
            onChange={setSeating}
          />
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>
            Отмена
          </Button>
          <Button disabled={pending} onClick={() => onSave(seating)}>
            {pending && <LoaderCircle className="animate-spin" />}
            Сохранить
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
