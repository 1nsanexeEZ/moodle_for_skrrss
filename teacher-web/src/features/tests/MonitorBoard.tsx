import { Ban, Clock, Loader2, Lock, Play, TimerReset } from "lucide-react"
import { useEffect, useState, type CSSProperties } from "react"
import { toast } from "sonner"

import { GradeBadge } from "@/components/GradeBadge"
import { StudentAvatar } from "@/components/StudentAvatar"
import { Button } from "@/components/ui/button"
import { errorText } from "@/lib/api/client"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useAddTime, useContinueAttempt, type AttemptBrief } from "./api"
import { JesterHat } from "./JesterHat"
import { ATTEMPT_STATUS_LABELS, remaining, splitAttempts, violationLabel } from "./shared"

const VIOLATION_FORMS = ["нарушение", "нарушения", "нарушений"] as const
const timeFormat = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" })

/** Тикаем раз в секунду, чтобы оставшееся время на карточках шло вживую. */
function useNow() {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [])
  return now
}

/**
 * Кто только что пропал из списка «Пишут», потому что пытался списать: держим их карточки ещё
 * немного, чтобы они успели «уехать» направо, а не исчезли мгновенно.
 */
function useJustCaught(writing: AttemptBrief[], caughtIds: Set<number>, ms = 650) {
  const key = writing.map((a) => a.id).join(",")
  const [prev, setPrev] = useState({ key, items: writing })
  const [leaving, setLeaving] = useState<AttemptBrief[]>([])
  if (prev.key !== key) {
    const ids = new Set(writing.map((a) => a.id))
    const gone = prev.items.filter((a) => !ids.has(a.id) && caughtIds.has(a.id))
    setPrev({ key, items: writing })
    if (gone.length) setLeaving((current) => [...current, ...gone])
  }
  useEffect(() => {
    if (leaving.length === 0) return
    const id = setTimeout(() => setLeaving([]), ms)
    return () => clearTimeout(id)
  }, [leaving, ms])
  return leaving
}

type BoardProps = {
  attempts: AttemptBrief[]
  sessionId: number
  onAnnul: (attempt: AttemptBrief) => void
  projector?: boolean
}

export function MonitorBoard({ attempts, sessionId, onAnnul, projector = false }: BoardProps) {
  const now = useNow()
  const { writing, caught, finished } = splitAttempts(attempts)
  const leaving = useJustCaught(writing, new Set(caught.map((a) => a.id)))
  const leavingIds = new Set(leaving.map((a) => a.id))
  const writingCards = [
    ...writing,
    ...leaving.filter((a) => !writing.some((w) => w.id === a.id)),
  ].sort((a, b) => a.id - b.id)

  return (
    <div
      className={cn(
        "grid items-start gap-5 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]",
        projector && "xl:gap-8",
      )}
    >
      <section className="@container rounded-3xl border bg-card/60 p-4 shadow-xs sm:p-5">
        <ColumnTitle icon={Loader2} title="Пишут" count={writing.length} className="text-primary" />
        {writingCards.length === 0 ? (
          <p className="rounded-2xl border border-dashed px-4 py-8 text-center text-sm text-muted-foreground">
            {attempts.length === 0
              ? "Ещё никто не начал тест — карточки появятся по мере подключения."
              : "Сейчас никто не пишет."}
          </p>
        ) : (
          <ul className="grid gap-3 @lg:grid-cols-2 @4xl:grid-cols-3">
            {writingCards.map((attempt) => (
              <WritingCard
                key={attempt.id}
                attempt={attempt}
                sessionId={sessionId}
                now={now}
                leaving={leavingIds.has(attempt.id)}
              />
            ))}
          </ul>
        )}

        {finished.length > 0 && (
          <div className="mt-5 border-t pt-4">
            <div className="mb-2 text-xs font-medium tracking-wide text-muted-foreground uppercase">
              Сдали честно · {finished.length}
            </div>
            <ul className="flex flex-wrap gap-2">
              {finished.map((attempt) => (
                <FinishedChip key={attempt.id} attempt={attempt} />
              ))}
            </ul>
          </div>
        )}
      </section>

      <CheatersPanel caught={caught} sessionId={sessionId} now={now} onAnnul={onAnnul} />
    </div>
  )
}

function ColumnTitle({
  icon: Icon,
  title,
  count,
  className,
}: {
  icon: typeof Loader2
  title: string
  count: number
  className?: string
}) {
  return (
    <div className="mb-4 flex items-center gap-2">
      <Icon className={cn("size-5", className)} />
      <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
      <span className="ml-auto rounded-full bg-muted px-2.5 py-0.5 text-sm font-medium tabular">
        {count}
      </span>
    </div>
  )
}

function Progress({ answered, total }: { answered: number; total: number }) {
  const percent = total > 0 ? Math.min(100, Math.round((answered / total) * 100)) : 0
  return (
    <div>
      <div className="mb-1 flex justify-between text-xs text-muted-foreground">
        <span>Отвечено</span>
        <span className="tabular">{total > 0 ? `${answered} из ${total}` : answered}</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-muted">
        <div
          className="h-full rounded-full bg-primary transition-[width] duration-500"
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  )
}

function TimeLeft({ deadline, now }: { deadline: string; now: number }) {
  const lastMinute = new Date(deadline).getTime() - now < 60_000
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 font-mono text-sm tabular",
        lastMinute ? "text-warning" : "text-muted-foreground",
      )}
    >
      <Clock className="size-3.5" />
      {remaining(deadline, now)}
    </span>
  )
}

function WritingCard({
  attempt,
  sessionId,
  now,
  leaving,
}: {
  attempt: AttemptBrief
  sessionId: number
  now: number
  leaving: boolean
}) {
  const addTime = useAddTime()
  return (
    <li
      className={cn(
        "rounded-2xl border border-transparent bg-card p-3.5 shadow-card",
        leaving && "caught-out border-destructive/60",
      )}
      aria-hidden={leaving || undefined}
    >
      <div className="flex items-center gap-2.5">
        <StudentAvatar name={attempt.student_name} />
        <div className="min-w-0 flex-1 truncate font-medium" title={attempt.student_name}>
          {attempt.student_name}
        </div>
      </div>
      <div className="mt-3">
        <Progress answered={attempt.answered} total={attempt.question_count} />
      </div>
      <div className="mt-2 flex items-center justify-between gap-2">
        <Button
          size="xs"
          variant="ghost"
          className="-ml-1.5 text-muted-foreground"
          disabled={addTime.isPending || leaving}
          onClick={() =>
            addTime.mutate(
              { attemptId: attempt.id, seconds: 300, sessionId },
              { onError: (e) => toast.error(errorText(e)) },
            )
          }
        >
          <TimerReset />
          +5 минут
        </Button>
        <TimeLeft deadline={attempt.deadline_at} now={now} />
      </div>
    </li>
  )
}

function FinishedChip({ attempt }: { attempt: AttemptBrief }) {
  return (
    <li
      className="flex items-center gap-2 rounded-full border bg-card py-1 pr-1 pl-1 shadow-xs"
      title={ATTEMPT_STATUS_LABELS[attempt.status]}
    >
      <StudentAvatar name={attempt.student_name} className="size-6 text-[10px]" />
      <span className="text-sm">{attempt.student_name}</span>
      {attempt.status === "timed_out" && <Clock className="size-3.5 text-warning" />}
      <GradeBadge value={attempt.grade} size="sm" className="rounded-full" />
    </li>
  )
}

// --- «Пытались списать» ---

const BUNTING = ["#ef4444", "#facc15", "#22c55e", "#3b82f6", "#a855f7"]

/** Гирлянда флажков вдоль верхнего края панели. */
function Bunting() {
  return (
    <div className="pointer-events-none absolute inset-x-0 top-0" aria-hidden>
      <div className="h-0.5 bg-amber-900/40 dark:bg-amber-200/30" />
      <div className="flex">
        {Array.from({ length: 24 }, (_, i) => (
          <span
            key={i}
            className="h-3.5 flex-1 opacity-85 [clip-path:polygon(8%_0,92%_0,50%_100%)]"
            style={{ backgroundColor: BUNTING[i % BUNTING.length] }}
          />
        ))}
      </div>
    </div>
  )
}

function CheatersPanel({
  caught,
  sessionId,
  now,
  onAnnul,
}: {
  caught: AttemptBrief[]
  sessionId: number
  now: number
  onAnnul: (attempt: AttemptBrief) => void
}) {
  return (
    <section
      className={cn(
        "relative overflow-hidden rounded-3xl border border-amber-500/30 p-4 pt-8 shadow-xs sm:p-5 sm:pt-9",
        "bg-amber-50/70 dark:bg-amber-950/20",
        "bg-[repeating-linear-gradient(135deg,transparent_0_22px,oklch(0.8_0.15_70/0.08)_22px_44px)] dark:bg-[repeating-linear-gradient(135deg,transparent_0_22px,oklch(0.8_0.15_70/0.035)_22px_44px)]",
      )}
    >
      <Bunting />
      <div className="mb-2 flex items-center gap-2">
        <JesterHat className="h-9 w-auto shrink-0" />
        <h2 className="text-xl font-extrabold tracking-tight text-amber-900 sm:text-2xl dark:text-amber-200">
          Пытались списать
        </h2>
        <span className="ml-auto rounded-full bg-destructive/12 px-2.5 py-0.5 text-sm font-semibold text-destructive tabular">
          {caught.length}
        </span>
      </div>

      {caught.length === 0 ? (
        <div className="flex flex-col items-center gap-2 py-10 text-center text-sm text-amber-900/70 dark:text-amber-200/70">
          <JesterHat className="w-20 opacity-40 grayscale" />
          Попыток списать нет.
        </div>
      ) : (
        <ul className="mt-3 grid grid-cols-[repeat(auto-fill,minmax(11rem,1fr))] gap-x-5 gap-y-3 px-1 sm:px-2">
          {caught.map((attempt) => (
            <CaughtCard
              key={attempt.id}
              attempt={attempt}
              sessionId={sessionId}
              now={now}
              onAnnul={onAnnul}
            />
          ))}
        </ul>
      )}
    </section>
  )
}

function CaughtCard({
  attempt,
  sessionId,
  now,
  onAnnul,
}: {
  attempt: AttemptBrief
  sessionId: number
  now: number
  onAnnul: (attempt: AttemptBrief) => void
}) {
  const continueAttempt = useContinueAttempt()
  const locked = attempt.status === "locked"
  const annulled = attempt.status === "annulled"
  // Разная длина верёвок и сдвиг фазы, чтобы карточки качались вразнобой.
  const style = {
    "--swing-delay": `${(attempt.id % 5) * 0.35}s`,
  } as CSSProperties
  const rope = 14 + (attempt.id % 3) * 10

  return (
    <li className="jester-hang flex flex-col items-center" style={style}>
      <span className="size-2.5 rounded-full bg-amber-800 ring-2 ring-amber-900/20 dark:bg-amber-300" />
      <span className="w-px bg-amber-900/50 dark:bg-amber-200/50" style={{ height: rope }} />

      <div
        className={cn(
          "relative w-full rounded-2xl border bg-card px-3 pt-2 pb-3 text-center shadow-sm",
          locked && "border-destructive/70 ring-2 ring-destructive/30",
          annulled && "opacity-80",
        )}
      >
        <div className="flex flex-col items-center">
          <JesterHat className="relative z-10 -mb-5 w-[5.5rem]" />
          <StudentAvatar name={attempt.student_name} size="lg" />
        </div>
        <div className="mt-2 truncate font-semibold" title={attempt.student_name}>
          {attempt.student_name}
        </div>

        <div className="mt-1 flex flex-wrap items-center justify-center gap-x-1.5 gap-y-0.5 text-xs">
          {locked && (
            <span className="inline-flex items-center gap-1 font-medium text-destructive">
              <Lock className="size-3.5" />
              Ждёт решения
            </span>
          )}
          {attempt.status === "in_progress" && (
            <>
              <span className="text-muted-foreground">Пишет дальше</span>
              <TimeLeft deadline={attempt.deadline_at} now={now} />
            </>
          )}
          {(attempt.status === "submitted" || attempt.status === "timed_out") && (
            <>
              <span className="text-muted-foreground">{ATTEMPT_STATUS_LABELS[attempt.status]}</span>
              <GradeBadge value={attempt.grade} size="sm" />
            </>
          )}
        </div>

        {annulled && (
          <div className="mx-auto mt-2 w-fit -rotate-6 rounded-md border-2 border-destructive px-2 py-0.5 text-xs font-black tracking-widest text-destructive uppercase">
            Аннулирован · 2
          </div>
        )}

        {(locked || attempt.status === "in_progress") && (
          <div className="mt-2 text-left">
            <Progress answered={attempt.answered} total={attempt.question_count} />
          </div>
        )}

        {locked && (
          <div className="mt-3 grid gap-1.5">
            <Button
              size="sm"
              variant="outline"
              disabled={continueAttempt.isPending}
              onClick={() =>
                continueAttempt.mutate(
                  { attemptId: attempt.id, sessionId },
                  {
                    onSuccess: () =>
                      toast.success("Попытка разблокирована, отметка о попытке списать остаётся"),
                    onError: (e) => toast.error(errorText(e)),
                  },
                )
              }
            >
              <Play />
              Продолжить
            </Button>
            <Button size="sm" variant="destructive" onClick={() => onAnnul(attempt)}>
              <Ban />
              Аннулировать
            </Button>
          </div>
        )}
      </div>

      {/* Табличка под карточкой: за что и сколько раз */}
      <span className="h-2 w-px bg-amber-900/50 dark:bg-amber-200/50" />
      <div className="w-[92%] rounded-lg border border-dashed border-amber-700/40 bg-amber-100 px-2 py-1.5 text-center text-xs text-amber-950 shadow-xs dark:border-amber-300/30 dark:bg-amber-900/40 dark:text-amber-100">
        <div className="font-semibold">{violationLabel(attempt.last_event)}</div>
        <div className="mt-0.5 opacity-75">
          {pluralize(attempt.violations, VIOLATION_FORMS)}
          {attempt.first_violation_at &&
            ` · с ${timeFormat.format(new Date(attempt.first_violation_at))}`}
        </div>
      </div>
    </li>
  )
}
