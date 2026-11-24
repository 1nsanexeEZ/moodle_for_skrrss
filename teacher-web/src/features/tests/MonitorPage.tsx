import {
  CheckCircle2,
  CircleDashed,
  Drama,
  Loader2,
  Minimize2,
  Projector,
  Square,
} from "lucide-react"
import { useCallback, useEffect, useState } from "react"
import { useParams } from "react-router"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/ConfirmDialog"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { Button } from "@/components/ui/button"
import { DisciplineMismatchNotice } from "@/features/disciplines/DisciplineMismatchNotice"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { errorText } from "@/lib/api/client"
import { cn } from "@/lib/utils"

import {
  useCloseSession,
  useFinishAttempt,
  useMonitor,
  type AttemptBrief,
  type TestSessionMonitor,
} from "./api"
import { MonitorBoard } from "./MonitorBoard"
import { splitAttempts } from "./shared"

/**
 * Режим «На проектор»: дашборд поверх всего интерфейса и, если браузер разрешит, во весь
 * экран. Выход — кнопкой или Esc (в полноэкранном режиме Esc сначала обрабатывает браузер,
 * поэтому слушаем и fullscreenchange).
 */
function useProjector(paused: boolean) {
  const [on, setOn] = useState(false)

  const enter = useCallback(() => {
    setOn(true)
    document.documentElement.requestFullscreen?.().catch(() => {})
  }, [])

  const exit = useCallback(() => {
    setOn(false)
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
  }, [])

  useEffect(() => {
    if (!on) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !paused) exit()
    }
    const onFullscreen = () => {
      if (!document.fullscreenElement) setOn(false)
    }
    const overflow = document.body.style.overflow
    document.body.style.overflow = "hidden"
    window.addEventListener("keydown", onKey)
    document.addEventListener("fullscreenchange", onFullscreen)
    return () => {
      document.body.style.overflow = overflow
      window.removeEventListener("keydown", onKey)
      document.removeEventListener("fullscreenchange", onFullscreen)
    }
  }, [on, paused, exit])

  // Ушли со страницы прямо из проектора — не оставляем браузер во весь экран.
  useEffect(
    () => () => {
      if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
    },
    [],
  )

  return { on, enter, exit }
}

export function MonitorPage() {
  const params = useParams()
  const sessionId = Number(params.sessionId)
  const { data, isPending } = useMonitor(sessionId)
  const closeSession = useCloseSession()
  const finishAttempt = useFinishAttempt()
  const [closing, setClosing] = useState(false)
  const [annulTarget, setAnnulTarget] = useState<AttemptBrief | null>(null)
  const projector = useProjector(closing || annulTarget !== null)

  if (isPending || !data) return <InlineLoader />

  const isOpen = data.status === "open"
  const board = (
    <MonitorBoard
      attempts={data.attempts}
      sessionId={sessionId}
      onAnnul={setAnnulTarget}
      projector={projector.on}
    />
  )

  return (
    <>
      {projector.on ? (
        <div className="fixed inset-0 z-50 overflow-y-auto bg-background">
          <div className="mx-auto flex w-full max-w-[110rem] flex-col gap-5 p-4 sm:p-6 xl:p-8">
            <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
              <div className="min-w-0">
                <h1 className="truncate text-2xl font-semibold tracking-tight xl:text-3xl">
                  {data.test_title}
                </h1>
                <p className="text-sm text-muted-foreground">
                  Группа {data.group_name} · {isOpen ? "идёт" : "завершён"}
                </p>
              </div>
              <Counters data={data} compact className="ml-auto" />
              <Button variant="outline" onClick={projector.exit}>
                <Minimize2 />
                Выйти
                <kbd className="rounded border bg-muted px-1 font-mono text-[10px] text-muted-foreground">
                  Esc
                </kbd>
              </Button>
            </div>
            {board}
          </div>
        </div>
      ) : (
        <>
          <PageHeader
            back={{ to: "/tests/sessions", label: "К запускам" }}
            title={data.test_title}
            tag={<DisciplineTag discipline={data.discipline} />}
            description={`Группа ${data.group_name} · ${isOpen ? "идёт" : "завершён"}`}
            actions={
              <>
                <Button variant="outline" onClick={projector.enter}>
                  <Projector />
                  На проектор
                </Button>
                {isOpen && (
                  <Button variant="destructive" onClick={() => setClosing(true)}>
                    <Square />
                    Завершить тест
                  </Button>
                )}
              </>
            }
          />

          <DisciplineMismatchNotice discipline={data.discipline} />

          <Counters data={data} className="mb-6" />
          {board}
        </>
      )}

      <ConfirmDialog
        open={annulTarget !== null}
        onOpenChange={(open) => !open && setAnnulTarget(null)}
        title="Аннулировать попытку?"
        description={
          annulTarget &&
          `${annulTarget.student_name} получит оценку 2 за тест, продолжить попытку будет нельзя.`
        }
        confirmLabel="Аннулировать"
        destructive
        pending={finishAttempt.isPending}
        onConfirm={() =>
          annulTarget &&
          finishAttempt.mutate(
            { attemptId: annulTarget.id, sessionId },
            {
              onSuccess: () => {
                toast.success("Попытка аннулирована (оценка 2)")
                setAnnulTarget(null)
              },
              onError: (e) => toast.error(errorText(e)),
            },
          )
        }
      />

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

function Counters({
  data,
  compact = false,
  className,
}: {
  data: TestSessionMonitor
  compact?: boolean
  className?: string
}) {
  const { writing, caught, finished } = splitAttempts(data.attempts)
  const notStarted = Math.max(0, data.student_total - data.attempts.length)
  return (
    <div className={cn("grid grid-cols-2 gap-3 sm:grid-cols-4", className)}>
      <Stat
        label="Пишут"
        value={writing.length}
        className="text-primary"
        icon={Loader2}
        compact={compact}
      />
      <Stat
        label="Пытались списать"
        value={caught.length}
        className="text-destructive"
        icon={Drama}
        compact={compact}
      />
      <Stat
        label="Сдали"
        value={finished.length}
        className="text-success"
        icon={CheckCircle2}
        compact={compact}
      />
      <Stat
        label="Не начали"
        value={notStarted}
        className="text-muted-foreground"
        icon={CircleDashed}
        compact={compact}
      />
    </div>
  )
}

function Stat({
  label,
  value,
  className,
  icon: Icon,
  compact,
}: {
  label: string
  value: number
  className: string
  icon: typeof CheckCircle2
  compact: boolean
}) {
  return (
    <div className={cn("rounded-2xl bg-card shadow-card", compact ? "px-4 py-2" : "p-4")}>
      <div className="flex items-center justify-between gap-3">
        <span className="text-xs text-muted-foreground">{label}</span>
        <Icon className={cn("size-4", className)} />
      </div>
      <div
        className={cn("font-semibold tabular", compact ? "text-xl" : "mt-1 text-2xl", className)}
      >
        {value}
      </div>
    </div>
  )
}
