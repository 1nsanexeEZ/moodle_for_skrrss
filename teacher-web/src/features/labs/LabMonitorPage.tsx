import { Activity, CheckCircle2, CircleDashed, Clock3, Radio, Square, Users } from "lucide-react"
import { useState } from "react"
import { useParams } from "react-router"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/ConfirmDialog"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { DisciplineMismatchNotice } from "@/features/disciplines/DisciplineMismatchNotice"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { errorText } from "@/lib/api/client"
import { formatDateTime } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useChangeHintMode, useCloseLab, useLabMonitor } from "./api"
import { HINT_MODES, type HintMode } from "./hintModes"
import { describeDevice, stageLabel } from "./labViews"
import { ModemLabBoard } from "./ModemLabBoard"
import { SOLO_TRAINING_LABEL } from "./soloTraining"

const PAIR_STATUS = {
  waiting: { label: "Ожидает клиента", icon: CircleDashed, color: "text-muted-foreground" },
  monitoring: { label: "Клиент на связи", icon: Radio, color: "text-primary" },
  completed: { label: "Пара завершена", icon: CheckCircle2, color: "text-success" },
} as const

export function LabMonitorPage() {
  const params = useParams()
  const launchId = Number(params.launchId)
  const validId = Number.isSafeInteger(launchId) && launchId > 0
  const { data, isPending, isError } = useLabMonitor(launchId)
  const closeLab = useCloseLab()
  const changeMode = useChangeHintMode(launchId)
  const [confirmClose, setConfirmClose] = useState(false)

  if (!validId) return <p className="text-sm text-destructive">Некорректный запуск занятия.</p>
  if (isPending) return <InlineLoader />
  if (isError || !data) {
    return <p className="text-sm text-destructive">Не удалось загрузить запуск занятия.</p>
  }

  const active = data.status === "active"
  const connected = data.pairs.filter((pair) => pair.status === "monitoring").length
  const waiting = data.pairs.filter((pair) => pair.status === "waiting").length
  const observations = data.pairs.reduce((sum, pair) => sum + pair.observation_count, 0)

  return (
    <>
      <PageHeader
        back={
          data.lesson_id
            ? { to: `/plans/${data.lesson_id}`, label: "К практическому занятию" }
            : { to: "/labs", label: "К рабочим местам" }
        }
        title={data.solo ? `${data.lab_title} · ${SOLO_TRAINING_LABEL}` : data.lab_title}
        tag={<DisciplineTag discipline={data.discipline} />}
        description={`Группа ${data.group_name} · запущена ${formatDateTime(data.started_at)}${data.lesson_round ? ` · практическое занятие, смена ${data.lesson_round}` : ""}`}
        actions={
          active && (
            <>
              <label className="flex items-center gap-2 text-xs text-muted-foreground">
                Подсказки
                <select
                  className="h-9 rounded-lg border bg-background px-2 text-sm text-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  value={data.hint_mode ?? "training"}
                  disabled={changeMode.isPending}
                  onChange={(event) =>
                    changeMode.mutate(event.target.value as HintMode, {
                      onSuccess: (launch) =>
                        toast.success(
                          `Режим: ${HINT_MODES.find((m) => m.value === launch.hint_mode)?.label}`,
                        ),
                      onError: (error) => toast.error(errorText(error)),
                    })
                  }
                >
                  {HINT_MODES.map((mode) => (
                    <option key={mode.value} value={mode.value}>
                      {mode.label}
                    </option>
                  ))}
                </select>
              </label>
              <Button variant="destructive" onClick={() => setConfirmClose(true)}>
                <Square />
                Завершить РМ
              </Button>
            </>
          )
        }
      />

      <DisciplineMismatchNotice discipline={data.discipline} />

      {data.setup === "modems" ? (
        <ModemLabBoard launch={data} />
      ) : (
        <>
          <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat icon={Users} label="Пар" value={data.pairs.length} />
            <Stat icon={Radio} label="Клиент на связи" value={connected} className="text-primary" />
            <Stat icon={CircleDashed} label="Ожидают клиента" value={waiting} />
            <Stat
              icon={Activity}
              label="Наблюдений"
              value={observations}
              className="text-success"
            />
          </div>

          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h2 className="font-semibold">Ход занятия по парам</h2>
              <p className="mt-1 text-xs text-muted-foreground">
                {active
                  ? "Статусы обновляются автоматически каждые 2 секунды."
                  : "Запуск завершён; новые отчёты больше не принимаются."}
              </p>
            </div>
            <Badge
              className={cn(
                active && "bg-success/12 text-success ring-1 ring-success/25 ring-inset",
              )}
              variant={active ? "secondary" : "outline"}
            >
              {active ? "Идёт" : "Завершён"}
            </Badge>
          </div>

          {data.pairs.length ? (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {data.pairs.map((pair) => {
                const meta = active
                  ? PAIR_STATUS[pair.status]
                  : pair.status === "completed"
                    ? PAIR_STATUS.completed
                    : { label: "Запуск завершён", icon: Square, color: "text-muted-foreground" }
                const Icon = meta.icon
                return (
                  <article key={pair.id} className="rounded-2xl bg-card p-4 shadow-card">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3">
                        <span className="flex size-9 items-center justify-center rounded-xl bg-muted text-sm font-semibold">
                          {String(pair.position).padStart(2, "0")}
                        </span>
                        <div>
                          <div className="font-semibold">Пара {pair.position}</div>
                          <div
                            className={cn("mt-0.5 flex items-center gap-1.5 text-xs", meta.color)}
                          >
                            <Icon className="size-3.5" />
                            {meta.label}
                          </div>
                        </div>
                      </div>
                      <span className="text-right">
                        <span className="block text-lg font-semibold tabular">
                          {pair.observation_count}
                        </span>
                        <span className="text-[11px] text-muted-foreground">отчётов</span>
                      </span>
                    </div>

                    <div className="my-4 space-y-2 border-y py-3">
                      {pair.members.map((member) => (
                        <div
                          key={member.student_id}
                          className="flex items-center justify-between gap-2"
                        >
                          <span className="min-w-0">
                            <span className="block truncate text-sm font-medium">
                              {member.full_name}
                            </span>
                            {member.device_status && (
                              <span className="mt-0.5 block truncate text-xs text-muted-foreground">
                                {describeDevice(member.device_status)}
                              </span>
                            )}
                          </span>
                          <span className="shrink-0 text-xs text-muted-foreground">
                            {!active
                              ? member.last_seen_at
                                ? `последний контакт ${formatDateTime(member.last_seen_at)}`
                                : "не подключался"
                              : member.is_online
                                ? "на связи"
                                : member.last_seen_at
                                  ? `не в сети · ${formatDateTime(member.last_seen_at)}`
                                  : "не подключался"}
                          </span>
                        </div>
                      ))}
                    </div>

                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="flex items-center gap-1.5 text-muted-foreground">
                        <Clock3 className="size-3.5" />
                        {pair.last_report_at
                          ? `Отчёт ${formatDateTime(pair.last_report_at)}`
                          : "Отчётов пока нет"}
                      </span>
                      <Badge variant="outline" className="max-w-40 truncate">
                        {stageLabel(data.discipline, pair.stage)}
                      </Badge>
                    </div>
                  </article>
                )
              })}
            </div>
          ) : (
            <div className="rounded-2xl border border-dashed py-12 text-center text-sm text-muted-foreground">
              В запуске нет пар.
            </div>
          )}
        </>
      )}

      <ConfirmDialog
        open={confirmClose}
        onOpenChange={setConfirmClose}
        title="Завершить РМ?"
        description="Клиенты перестанут получать задания, а backend перестанет принимать новые наблюдения для этого запуска."
        confirmLabel="Завершить"
        destructive
        pending={closeLab.isPending}
        onConfirm={() =>
          closeLab.mutate(launchId, {
            onSuccess: () => {
              toast.success("РМ завершено")
              setConfirmClose(false)
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
    </>
  )
}

function Stat({
  icon: Icon,
  label,
  value,
  className,
}: {
  icon: typeof Radio
  label: string
  value: number
  className?: string
}) {
  return (
    <div className="rounded-2xl bg-card p-4 shadow-card">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted-foreground">{label}</span>
        <Icon className={cn("size-4 text-muted-foreground", className)} />
      </div>
      <div className={cn("mt-1 text-2xl font-semibold tabular", className)}>{value}</div>
    </div>
  )
}
