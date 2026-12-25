import { CheckCircle2, Clock3, Monitor, Radio, SatelliteDish, TriangleAlert } from "lucide-react"
import type { ReactNode } from "react"
import { Link } from "react-router"

import { RowChevron } from "@/components/RowChevron"
import { Badge } from "@/components/ui/badge"
import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { cn } from "@/lib/utils"

import { useLabBoard, type LabBoard } from "./api"
import { stageLabel } from "./labViews"
import { ROLE_TITLES } from "./modem-setup/wiring"
import { SOLO_TRAINING_LABEL } from "./soloTraining"

type BoardLaunch = LabBoard["launches"][number]
type BoardPair = BoardLaunch["pairs"][number]
type BoardModem = BoardPair["modems"][number]

const timeFormat = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" })

/** «42 мин», «1 ч 5 мин» — сколько прошло от from до to (оба по часам сервера). */
function elapsed(from: string, to: string): string {
  const minutes = Math.max(0, Math.floor((Date.parse(to) - Date.parse(from)) / 60_000))
  return minutes < 60 ? `${minutes} мин` : `${Math.floor(minutes / 60)} ч ${minutes % 60} мин`
}

function percentTone(percent: number): string {
  if (percent >= 100) return "bg-success"
  if (percent >= 60) return "bg-primary"
  if (percent >= 25) return "bg-warning"
  return "bg-muted-foreground/40"
}

/**
 * Борда над каталогом: все идущие занятия разом — группы модемов, кто за чем сидит, процент и
 * этап. Обновляется так же часто, как страница занятия. Клик по карточке — на страницу занятия.
 */
export function LabsBoard() {
  const { data } = useLabBoard()
  if (!data) return null

  if (!data.launches.length) {
    return (
      <p className="mb-6 flex items-center gap-2 text-sm text-muted-foreground">
        <Radio className="size-4" />
        Сейчас РМ не идут — запущенные появятся здесь с прогрессом по группам.
      </p>
    )
  }

  return (
    <section className="mb-10" aria-labelledby="labs-board-title">
      <div className="mb-4 flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="relative flex size-2.5">
          <span className="absolute inline-flex size-full animate-ping rounded-full bg-success opacity-60 motion-reduce:animate-none" />
          <span className="relative inline-flex size-2.5 rounded-full bg-success" />
        </span>
        <h2 id="labs-board-title" className="font-semibold">
          Идут сейчас
        </h2>
        <Badge variant="secondary">{data.launches.length}</Badge>
        <span className="text-xs text-muted-foreground">
          Обновляется автоматически каждые 2 секунды
        </span>
      </div>
      <div className="grid gap-4">
        {data.launches.map((launch) => (
          <LaunchCard key={launch.id} launch={launch} now={data.now} />
        ))}
      </div>
    </section>
  )
}

function LaunchCard({ launch, now }: { launch: BoardLaunch; now: string }) {
  const { discipline } = useDiscipline()
  const withModems = launch.setup === "modems"
  const pairs = launch.pairs
  // Краткая борда не отдаёт solo. Только индивидуальный запуск с модемом состоит из одного места.
  const solo = withModems && pairs.length === 1 && pairs[0].modems.length === 1
  const average = pairs.length
    ? Math.round(pairs.reduce((sum, pair) => sum + pair.percent, 0) / pairs.length)
    : 0
  const completed = pairs.filter((pair) => pair.completed_at || pair.status === "completed").length
  const modems = pairs.flatMap((pair) => pair.modems)
  const online = modems.filter((modem) => modem.state === "online").length
  const members = pairs.flatMap((pair) => pair.members)
  const membersOnline = members.filter((member) => member.is_online).length

  return (
    <Link
      to={`/labs/launches/${launch.id}`}
      className="group block lift overflow-hidden rounded-2xl bg-card shadow-card"
      aria-label={`${launch.lab_title}, группа ${launch.group_name}: открыть РМ`}
    >
      <div className="flex flex-wrap items-center gap-x-5 gap-y-3 border-b px-5 py-4">
        <div className="min-w-0 flex-1 basis-64">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-lg leading-6 font-semibold">{launch.lab_title}</h3>
            {solo && <Badge variant="outline">{SOLO_TRAINING_LABEL}</Badge>}
            {launch.discipline !== discipline && <DisciplineTag discipline={launch.discipline} />}
          </div>
          <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted-foreground">
            <span className="font-semibold text-foreground">Группа {launch.group_name}</span>
            <span className="flex items-center gap-1.5" title="Сколько идёт РМ">
              <Clock3 className="size-3.5" />
              идёт {elapsed(launch.started_at, now)} · с{" "}
              {timeFormat.format(new Date(launch.started_at))}
            </span>
          </p>
        </div>
        <div className="flex items-center gap-5 text-right">
          {withModems ? (
            <>
              <Summary
                value={`${online}/${modems.length}`}
                label="модемов на связи"
                className={online < modems.length ? "text-destructive" : undefined}
              />
              <Summary
                value={`${completed}/${pairs.length}`}
                label="выполнили"
                className={completed ? "text-success" : undefined}
              />
              <Summary value={`${average}%`} label={solo ? "прогресс" : "в среднем"} large />
            </>
          ) : (
            <Summary
              value={`${membersOnline}/${members.length}`}
              label="на связи"
              className={membersOnline ? "text-primary" : undefined}
            />
          )}
          <RowChevron className="-ml-2" />
        </div>
      </div>

      {pairs.length ? (
        <ul className="divide-y">
          {pairs.map((pair) => (
            <PairRow
              key={pair.id}
              pair={pair}
              launch={launch}
              solo={solo}
              title={
                solo ? "Задание" : `${pair.modems.length > 2 ? "Группа" : "Пара"} ${pair.position}`
              }
            />
          ))}
        </ul>
      ) : (
        <p className="px-5 py-4 text-sm text-muted-foreground">В запуске нет пар.</p>
      )}
    </Link>
  )
}

function Summary({
  value,
  label,
  large,
  className,
}: {
  value: string
  label: string
  large?: boolean
  className?: string
}) {
  return (
    <span className="block">
      <span
        className={cn(
          "block leading-none font-semibold tabular",
          large ? "text-3xl" : "text-xl",
          className,
        )}
      >
        {value}
      </span>
      <span className="mt-1 block text-[11px] text-muted-foreground">{label}</span>
    </span>
  )
}

function PairRow({
  pair,
  launch,
  solo,
  title,
}: {
  pair: BoardPair
  launch: BoardLaunch
  solo: boolean
  title: string
}) {
  const withModems = launch.setup === "modems"
  const done = !!pair.completed_at || pair.status === "completed"
  return (
    <li className="grid gap-x-5 gap-y-2 px-5 py-3 sm:grid-cols-[6rem_minmax(0,1fr)_auto] sm:items-center">
      <div className="flex items-center gap-2 sm:block">
        <div className="font-semibold">{title}</div>
        {pair.frequency_plan != null && (
          <span className="text-xs text-muted-foreground sm:block">
            план № {pair.frequency_plan}
          </span>
        )}
      </div>

      <div className="min-w-0">
        {withModems ? (
          <>
            <div className="flex items-center gap-3">
              <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-muted">
                <div
                  className={cn(
                    "h-full rounded-full transition-all duration-700",
                    percentTone(pair.percent),
                  )}
                  style={{ width: `${pair.percent}%` }}
                />
              </div>
              {pair.stages.length > 0 && (
                <ol className="hidden w-28 shrink-0 gap-0.5 md:flex" aria-label="Этапы">
                  {pair.stages.map((stage) => (
                    <li
                      key={stage.key}
                      title={`${stage.title}: ${stage.passed} из ${stage.total}`}
                      className={cn(
                        "h-1.5 flex-1 rounded-full",
                        stage.passed === stage.total
                          ? "bg-success"
                          : stage.passed > 0
                            ? "bg-warning"
                            : "bg-muted",
                      )}
                    />
                  ))}
                </ol>
              )}
            </div>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
              {done ? (
                <span className="flex items-center gap-1.5 font-medium text-success">
                  <CheckCircle2 className="size-4" />
                  Выполнено
                  {pair.completed_at && ` за ${elapsed(launch.started_at, pair.completed_at)}`}
                </span>
              ) : (
                <span className="min-w-0">
                  <span className="text-muted-foreground">Этап: </span>
                  <span className="font-medium">{pair.stage_title ?? pair.stage}</span>
                </span>
              )}
              {!solo && <PairFlags pair={pair} />}
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {pair.modems.map((modem) => (
                <ModemChip key={modem.position} modem={modem} />
              ))}
            </div>
          </>
        ) : (
          <>
            <div className="text-sm">
              <span className="text-muted-foreground">Этап: </span>
              <span className="font-medium">{stageLabel(launch.discipline, pair.stage)}</span>
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {pair.members.map((member) => (
                <span
                  key={member.student_id}
                  className="flex items-center gap-1.5 rounded-lg bg-muted/60 px-2 py-1 text-sm"
                >
                  <StateDot state={member.is_online ? "online" : "offline"} />
                  {member.short_name}
                </span>
              ))}
            </div>
          </>
        )}
      </div>

      <div className="text-right sm:min-w-16">
        {withModems ? (
          <>
            <div className="text-2xl leading-none font-semibold tabular">{pair.percent}%</div>
            {pair.best_percent > pair.percent && (
              <div className="mt-1 text-[11px] text-muted-foreground">
                лучший {pair.best_percent}%
              </div>
            )}
          </>
        ) : (
          <span className="text-xs text-muted-foreground">
            {pair.status === "monitoring"
              ? "клиент на связи"
              : pair.status === "completed"
                ? "завершена"
                : "ждёт клиента"}
          </span>
        )}
      </div>
    </li>
  )
}

/** Что мешает паре: чужая несущая на её частоте, связь не по заданию, модемы с прошлой группы. */
function PairFlags({ pair }: { pair: BoardPair }) {
  return (
    <>
      {pair.jammed && (
        <Flag title="На частоте приёма передаёт другая пара или сам модем">
          <TriangleAlert className="size-3.5 text-warning" />
          Частота занята
        </Flag>
      )}
      {pair.link_state === "off_task" && (
        <Flag title="Связь рабочая, но частоты или адреса не из задания">
          <Radio className="size-3.5 text-warning" />
          Линк не по заданию
        </Flag>
      )}
      {pair.start_percent > 0 && (
        <Flag title="Модемы не сбросили после прошлой группы: этот процент получен без работы">
          на старте {pair.start_percent}%
        </Flag>
      )}
    </>
  )
}

function Flag({ title, children }: { title: string; children: ReactNode }) {
  return (
    <span
      title={title}
      className="flex items-center gap-1 rounded-full bg-warning/12 px-2 py-0.5 text-xs font-medium text-foreground ring-1 ring-warning/30 ring-inset"
    >
      {children}
    </span>
  )
}

function StateDot({ state }: { state: BoardModem["state"] }) {
  return (
    <span
      className={cn(
        "size-2 shrink-0 rounded-full",
        state === "online"
          ? "bg-success"
          : state === "unknown"
            ? "bg-muted-foreground/50"
            : "bg-destructive",
      )}
    />
  )
}

const MODEM_STATE_TEXT: Record<BoardModem["state"], string> = {
  online: "на связи",
  unknown: "нет данных",
  offline: "нет связи",
  wrong_device: "по адресу другой модем",
}

/** Модем группы: состояние, роль, кто за ним сидит и с какого компьютера. */
function ModemChip({ modem }: { modem: BoardModem }) {
  const online = modem.state === "online"
  const problem = modem.error ?? (online ? null : MODEM_STATE_TEXT[modem.state])
  return (
    <span
      title={[modem.title, modem.device_name, problem].filter(Boolean).join(" · ")}
      className={cn(
        "flex max-w-full min-w-0 items-center gap-1.5 rounded-lg px-2 py-1 text-sm",
        online ? "bg-muted/60" : "bg-destructive/10 ring-1 ring-destructive/25 ring-inset",
      )}
    >
      <StateDot state={modem.state} />
      <span className="shrink-0 text-xs font-semibold text-muted-foreground">
        {modem.role ? ROLE_TITLES[modem.role] : modem.title}
      </span>
      <span className="truncate">{modem.student_name ?? "напарник"}</span>
      {modem.device_name && (
        <span className="hidden shrink-0 items-center gap-0.5 text-xs text-muted-foreground lg:flex">
          <Monitor className="size-3" />
          {modem.device_name}
        </span>
      )}
      {!online && (
        <span className="flex shrink-0 items-center gap-0.5 text-xs font-medium text-destructive">
          <SatelliteDish className="size-3" />
          {MODEM_STATE_TEXT[modem.state]}
        </span>
      )}
    </span>
  )
}
