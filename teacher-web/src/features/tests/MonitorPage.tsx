import {
  AlertTriangle,
  CheckCircle2,
  CircleDashed,
  Clock,
  Loader2,
  Play,
  Square,
  TimerReset,
} from "lucide-react"
import { useEffect, useState } from "react"
import { useParams } from "react-router"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/ConfirmDialog"
import { GradeBadge } from "@/components/GradeBadge"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { Button } from "@/components/ui/button"
import { DisciplineMismatchNotice } from "@/features/disciplines/DisciplineMismatchNotice"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { errorText } from "@/lib/api/client"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import {
  useAddTime,
  useCloseSession,
  useContinueAttempt,
  useFinishAttempt,
  useMonitor,
  type AttemptBrief,
} from "./api"
import { ATTEMPT_STATUS_LABELS, remaining } from "./shared"

const STATUS_META: Record<
  AttemptBrief["status"],
  { icon: typeof CheckCircle2; className: string }
> = {
  in_progress: { icon: Loader2, className: "text-primary" },
  locked: { icon: AlertTriangle, className: "text-destructive" },
  submitted: { icon: CheckCircle2, className: "text-success" },
  timed_out: { icon: Clock, className: "text-warning" },
  annulled: { icon: Square, className: "text-destructive" },
}

/** Тикаем раз в секунду, чтобы оставшееся время на карточках шло вживую. */
function useNow() {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])
  return now
}

function AttemptCard({ attempt, sessionId }: { attempt: AttemptBrief; sessionId: number }) {
  const now = useNow()
  const continueAttempt = useContinueAttempt()
  const finishAttempt = useFinishAttempt()
  const addTime = useAddTime()
  const meta = STATUS_META[attempt.status]
  const Icon = meta.icon
  const locked = attempt.status === "locked"
  const active = attempt.status === "in_progress" || locked
  const done = attempt.status === "submitted" || attempt.status === "timed_out"

  return (
    <div
      className={cn(
        "rounded-2xl border bg-card p-4 shadow-xs transition-colors",
        locked && "animate-pulse border-destructive/60 bg-destructive/5",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate font-medium">{attempt.student_name}</div>
          <div className={cn("mt-0.5 flex items-center gap-1.5 text-xs", meta.className)}>
            <Icon className={cn("size-3.5", attempt.status === "in_progress" && "animate-spin")} />
            {ATTEMPT_STATUS_LABELS[attempt.status]}
            {locked && attempt.last_event && (
              <span className="text-destructive">· {attempt.last_event}</span>
            )}
          </div>
        </div>
        {done || attempt.status === "annulled" ? (
          <GradeBadge value={attempt.grade} size="md" />
        ) : (
          <span className="font-mono text-sm text-muted-foreground tabular">
            {remaining(attempt.deadline_at, now)}
          </span>
        )}
      </div>

      <div className="mt-2 text-xs text-muted-foreground">
        Отвечено: {attempt.answered}
        {attempt.max_score != null && attempt.score != null && (
          <>
            {" "}
            · {attempt.score}/{attempt.max_score} баллов
          </>
        )}
      </div>

      {locked && (
        <div className="mt-3 flex gap-2">
          <Button
            size="sm"
            variant="outline"
            className="flex-1"
            disabled={continueAttempt.isPending}
            onClick={() =>
              continueAttempt.mutate(
                { attemptId: attempt.id, sessionId },
                { onError: (e) => toast.error(errorText(e)) },
              )
            }
          >
            <Play />
            Продолжить
          </Button>
          <Button
            size="sm"
            variant="destructive"
            className="flex-1"
            disabled={finishAttempt.isPending}
            onClick={() =>
              finishAttempt.mutate(
                { attemptId: attempt.id, sessionId },
                {
                  onSuccess: () => toast.success("Попытка аннулирована (оценка 2)"),
                  onError: (e) => toast.error(errorText(e)),
                },
              )
            }
          >
            <Square />
            Завершить
          </Button>
        </div>
      )}

      {active && !locked && (
        <Button
          size="sm"
          variant="ghost"
          className="mt-2 h-7 text-xs text-muted-foreground"
          disabled={addTime.isPending}
          onClick={() => addTime.mutate({ attemptId: attempt.id, seconds: 300, sessionId })}
        >
          <TimerReset className="size-3.5" />
          +5 минут
        </Button>
      )}
    </div>
  )
}

export function MonitorPage() {
  const params = useParams()
  const sessionId = Number(params.sessionId)
  const { data, isPending } = useMonitor(sessionId)
  const closeSession = useCloseSession()
  const [closing, setClosing] = useState(false)

  if (isPending || !data) return <InlineLoader />

  const attempts = data.attempts
  const writing = attempts.filter((a) => a.status === "in_progress").length
  const locked = attempts.filter((a) => a.status === "locked").length
  const finished = attempts.filter((a) =>
    ["submitted", "timed_out", "annulled"].includes(a.status),
  ).length
  const notStarted = data.student_total - attempts.length
  const isOpen = data.status === "open"

  return (
    <>
      <PageHeader
        back={{ to: "/tests/sessions", label: "К запускам" }}
        title={data.test_title}
        tag={<DisciplineTag discipline={data.discipline} />}
        description={`Группа ${data.group_name} · ${isOpen ? "идёт" : "завершён"}`}
        actions={
          isOpen && (
            <Button variant="destructive" onClick={() => setClosing(true)}>
              <Square />
              Завершить тест
            </Button>
          )
        }
      />

      <DisciplineMismatchNotice discipline={data.discipline} />

      <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Пишут" value={writing} className="text-primary" icon={Loader2} />
        <Stat label="Нарушения" value={locked} className="text-destructive" icon={AlertTriangle} />
        <Stat label="Завершили" value={finished} className="text-success" icon={CheckCircle2} />
        <Stat
          label="Не начали"
          value={Math.max(0, notStarted)}
          className="text-muted-foreground"
          icon={CircleDashed}
        />
      </div>

      {attempts.length === 0 ? (
        <div className="rounded-2xl border border-dashed py-14 text-center text-sm text-muted-foreground">
          Ещё никто не начал тест. Карточки студентов появятся здесь по мере подключения.
          <div className="mt-1">
            В группе {pluralize(data.student_total, ["студент", "студента", "студентов"])}.
          </div>
        </div>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {attempts.map((attempt) => (
            <AttemptCard key={attempt.id} attempt={attempt} sessionId={sessionId} />
          ))}
        </div>
      )}

      <ConfirmDialog
        open={closing}
        onOpenChange={setClosing}
        title="Завершить тест для группы?"
        description="Все незаконченные попытки будут сданы и получат оценку по текущим ответам. Новые студенты начать тест уже не смогут."
        confirmLabel="Завершить"
        destructive
        pending={closeSession.isPending}
        onConfirm={() =>
          closeSession.mutate(sessionId, {
            onSuccess: () => {
              toast.success("Тест завершён")
              setClosing(false)
            },
            onError: (e) => toast.error(errorText(e)),
          })
        }
      />
    </>
  )
}

function Stat({
  label,
  value,
  className,
  icon: Icon,
}: {
  label: string
  value: number
  className: string
  icon: typeof CheckCircle2
}) {
  return (
    <div className="rounded-2xl border bg-card p-4 shadow-xs">
      <div className="flex items-center justify-between">
        <span className="text-xs text-muted-foreground">{label}</span>
        <Icon className={cn("size-4", className)} />
      </div>
      <div className={cn("mt-1 text-2xl font-semibold tabular", className)}>{value}</div>
    </div>
  )
}
