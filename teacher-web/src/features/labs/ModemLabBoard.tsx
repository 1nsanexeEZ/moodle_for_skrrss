import {
  CheckCircle2,
  ChevronDown,
  Circle,
  CircleAlert,
  CircleHelp,
  ExternalLink,
  Gauge,
  ListTodo,
  Monitor,
  NotebookPen,
  Radio,
  SatelliteDish,
  TriangleAlert,
  Trophy,
} from "lucide-react"
import { Fragment, useState } from "react"

import { GradeBadge } from "@/components/GradeBadge"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import type { Schemas } from "@/lib/api/client"
import { cn } from "@/lib/utils"

import type { LabLaunch } from "./api"
import { LabGradesDialog } from "./LabGradesDialog"
import { RM3_NODES, RM3_NODE_TITLES } from "./modem-setup/rm3Assignment"
import { RoleBadge } from "./modem-setup/RoleBadge"
import { SOLO_TX_WARNING } from "./soloTraining"

type Pair = LabLaunch["pairs"][number]
type Stage = Schemas["ProgressStage"]
type PairModem = Schemas["LabPairModemOut"]
type PairAssignment = Schemas["PairAssignment"]
type Member = Pair["members"][number]

const timeFormat = new Intl.DateTimeFormat("ru-RU", { hour: "2-digit", minute: "2-digit" })

/** «через 12 мин» от начала лабораторной. */
function sinceStart(startedAt: string, at: string): string {
  const minutes = Math.max(0, Math.round((Date.parse(at) - Date.parse(startedAt)) / 60_000))
  return minutes < 60 ? `${minutes} мин` : `${Math.floor(minutes / 60)} ч ${minutes % 60} мин`
}

function percentTone(percent: number): string {
  if (percent >= 100) return "bg-success"
  if (percent >= 60) return "bg-primary"
  if (percent >= 25) return "bg-warning"
  return "bg-muted-foreground/40"
}

/** РМ № 2 и РМ № 3: не пара, а группа из нескольких модемов. */
function isGroup(pair: Pair): boolean {
  return pair.modems.length > 2
}

function linkText(launch: LabLaunch): string {
  const link = launch.link
  if (launch.pairs.some(isGroup)) return "Частоты и адреса модемов — из задания группы."
  // Р-448ТН: у станций № 1 и № 2 свои частоты из задания, среду связи не выбирают.
  const fixedPlan = launch.pairs.some((pair) =>
    pair.modems.some((modem) => modem.role === "station1" || modem.role === "station2"),
  )
  if (fixedPlan) return "Частоты и адреса станций № 1 и № 2 — из задания."
  if (!link) return ""
  if (link.medium === "satellite") {
    return `Связь через спутник, сдвиг ${link.translation_khz.toLocaleString("ru-RU")} кГц.`
  }
  if (link.medium === "cable") return "Кабель ПЧ внутри пары: пары друг друга не слышат."
  return "Общая шина ПЧ: все модемы слышат всех, у каждой пары свои частоты."
}

/** На общей среде частоту приёма пары занимает чужая несущая (пункты free_* этапа частот). */
function isJammed(pair: Pair): boolean {
  return !!pair.progress?.stages.some((stage) =>
    stage.items.some((item) => item.key.startsWith("free_") && item.ok === false),
  )
}

export function ModemLabBoard({ launch }: { launch: LabLaunch }) {
  const pairs = launch.pairs
  const average = pairs.length
    ? Math.round(pairs.reduce((sum, pair) => sum + pair.progress_percent, 0) / pairs.length)
    : 0
  const linked = pairs.filter((pair) => pair.progress?.link_up).length
  const offTask = pairs.filter((pair) => pair.progress?.link_state === "off_task").length
  const completed = pairs.filter((pair) => pair.completed_at).length
  const modems = pairs.flatMap((pair) => pair.modems)
  const online = modems.filter((modem) => modem.state === "online").length
  const graded = pairs.flatMap((pair) => pair.members).filter((member) => member.grade != null)
  const [grading, setGrading] = useState(false)

  return (
    <>
      <div
        className={cn(
          "mb-6 grid grid-cols-2 gap-3",
          launch.solo ? "lg:grid-cols-3" : "lg:grid-cols-4",
        )}
      >
        <Tile
          icon={Gauge}
          label={launch.solo ? "Прогресс" : "Средний прогресс"}
          value={`${average} %`}
        />
        {!launch.solo && (
          <Tile
            icon={Radio}
            label={offTask ? `Связь поднята · не по заданию: ${offTask}` : "Связь поднята"}
            value={`${linked} из ${pairs.length}`}
            className={offTask ? "text-warning" : "text-primary"}
          />
        )}
        <Tile
          icon={Trophy}
          label="Выполнили"
          value={`${completed} из ${pairs.length}`}
          className="text-success"
        />
        <Tile
          icon={SatelliteDish}
          label="Модемов на связи"
          value={`${online} из ${modems.length}`}
        />
      </div>

      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="font-semibold">
            {launch.solo ? "Настройка одного модема" : pairs.some(isGroup) ? "Группы" : "Пары"}
          </h2>
          <p className="mt-1 text-xs text-muted-foreground">
            {launch.status === "active"
              ? "Сервер опрашивает модемы каждые 5 секунд, настройки — каждые 15. Процент пересчитывается сам."
              : "Запуск завершён — показано последнее состояние."}{" "}
            {launch.solo ? "Связь с другими станциями не проверяется." : linkText(launch)}
          </p>
          {launch.solo && launch.status === "active" && (
            <p className="mt-1 text-sm font-medium text-warning">{SOLO_TX_WARNING}</p>
          )}
        </div>
        <Button
          variant={launch.status === "active" ? "outline" : "default"}
          onClick={() => setGrading(true)}
        >
          <NotebookPen />
          {graded.length ? `Оценки в журнале · ${graded.length}` : "Оценки в журнал"}
        </Button>
      </div>

      <div className="grid gap-4 lg:grid-cols-2 2xl:grid-cols-3">
        {pairs.map((pair) => (
          <PairCard
            key={pair.id}
            pair={pair}
            startedAt={launch.started_at}
            solo={launch.solo === true}
          />
        ))}
      </div>

      <LabGradesDialog launch={launch} open={grading} onOpenChange={setGrading} />
    </>
  )
}

/** Связь пары РМ № 1 относительно задания: зелёная — по заданию, жёлтая — рабочая, но не по нему. */
function LinkStateBadge({ state }: { state: Schemas["PairProgress"]["link_state"] }) {
  if (state === "task") {
    return (
      <Badge
        className="bg-success/12 text-success ring-1 ring-success/25 ring-inset"
        variant="secondary"
        title="Несущие приняты, частоты и IP routing совпадают с заданием пары"
      >
        <Radio />
        Линк по заданию
      </Badge>
    )
  }
  if (state === "off_task") {
    return (
      <Badge
        className="bg-warning/12 text-foreground ring-1 ring-warning/30 ring-inset"
        variant="secondary"
        title="Несущие приняты, IP routing станций сходится, но значения другие — см. «Что проверено»"
      >
        <Radio className="text-warning" />
        Линк не по заданию
      </Badge>
    )
  }
  if (state === "carrier") {
    return (
      <Badge
        variant="secondary"
        title="Демодуляторы приняли несущие, но TX map и SVLAN станций между собой не сходятся"
      >
        <Radio />
        Несущие приняты, IP не сходится
      </Badge>
    )
  }
  return null
}

/** Частоты и адреса, заданные паре: их сверяет сервер и видит обучающийся. */
function AssignmentTable({ assignment }: { assignment: PairAssignment }) {
  const stations = [assignment.station1, assignment.station2]
  const rows: [string, (station: PairAssignment["station1"]) => string][] = [
    ["TX, кГц", (station) => station.tx_khz.toLocaleString("ru-RU")],
    ["RX, кГц", (station) => station.rx_khz.toLocaleString("ru-RU")],
    ["IP модема", (station) => `${station.ip_address} /24`],
    ["SVLAN", (station) => String(station.svlan)],
  ]
  return (
    <dl className="mt-3 grid grid-cols-[auto_1fr_1fr] gap-x-3 gap-y-0.5 rounded-lg bg-muted/40 px-3 py-2 text-[11px] tabular-nums">
      <span />
      <span className="font-medium text-muted-foreground">Станция № 1</span>
      <span className="font-medium text-muted-foreground">Станция № 2</span>
      {rows.map(([title, value]) => (
        <Fragment key={title}>
          <dt className="whitespace-nowrap text-muted-foreground">{title}</dt>
          {stations.map((station, index) => (
            <dd key={index}>{value(station)}</dd>
          ))}
        </Fragment>
      ))}
    </dl>
  )
}

/** Частоты и адреса группы РМ № 2: их сверяет сервер и видит обучающийся. */
function Rm2AssignmentTable({ assignment }: { assignment: Schemas["Rm2Assignment"] }) {
  const khz = (value: number) => value.toLocaleString("ru-RU")
  const rows = [
    { title: "DAMA Hub", ...assignment.hub },
    {
      title: "DAMA Inroute",
      tx_khz: undefined,
      svlan: undefined,
      pc_address: undefined,
      ...assignment.inroute,
    },
    { title: "DAMA Station № 1", ...assignment.station1 },
    { title: "DAMA Station № 2", ...assignment.station2 },
  ]
  return (
    <dl className="mt-3 grid grid-cols-[auto_1fr_1fr_1fr_1fr_auto] gap-x-3 gap-y-0.5 rounded-lg bg-muted/40 px-3 py-2 text-[11px] tabular-nums">
      <span />
      <span className="font-medium text-muted-foreground">TX, кГц</span>
      <span className="font-medium text-muted-foreground">RX, кГц</span>
      <span className="font-medium text-muted-foreground">IP модема</span>
      <span className="font-medium text-muted-foreground">IP ПК</span>
      <span className="font-medium text-muted-foreground">SVLAN</span>
      {rows.map((row) => (
        <Fragment key={row.title}>
          <dt className="whitespace-nowrap text-muted-foreground">{row.title}</dt>
          <dd>{row.tx_khz ? khz(row.tx_khz) : "—"}</dd>
          <dd>{khz(row.rx_khz)}</dd>
          <dd>{row.ip_address}</dd>
          <dd>{row.pc_address ?? "—"}</dd>
          <dd>{row.svlan ?? "—"}</dd>
        </Fragment>
      ))}
    </dl>
  )
}

/** Частоты и адреса группы РМ № 3: их сверяет сервер и видит обучающийся. */
function Rm3AssignmentTable({ assignment }: { assignment: Schemas["Rm3Assignment"] }) {
  const khz = (value: number) => value.toLocaleString("ru-RU")
  const carriers = [
    { title: "Прямой канал", ...assignment.forward },
    { title: "Канал TDMA 1", ...assignment.tdma1 },
    { title: "Канал TDMA 2", ...assignment.tdma2 },
  ]
  const nodes = RM3_NODES.map((part) => ({ title: RM3_NODE_TITLES[part], ...assignment[part] }))
  const head = "font-medium text-muted-foreground"
  return (
    <dl className="mt-3 grid grid-cols-[auto_1fr_1fr_auto] gap-x-3 gap-y-0.5 rounded-lg bg-muted/40 px-3 py-2 text-[11px] tabular-nums">
      <span />
      <span className={head}>TX, кГц</span>
      <span className={head}>RX, кГц</span>
      <span />
      {carriers.map((row) => (
        <Fragment key={row.title}>
          <dt className="whitespace-nowrap text-muted-foreground">{row.title}</dt>
          <dd>{khz(row.tx_khz)}</dd>
          <dd>{khz(row.rx_khz)}</dd>
          <dd />
        </Fragment>
      ))}
      <span className="mt-1" />
      <span className={cn(head, "mt-1")}>IP модема</span>
      <span className={cn(head, "mt-1")}>IP ПК</span>
      <span className={cn(head, "mt-1")}>SVLAN</span>
      {nodes.map((row) => (
        <Fragment key={row.title}>
          <dt className="whitespace-nowrap text-muted-foreground">{row.title}</dt>
          <dd>{row.ip_address}</dd>
          <dd>{row.pc_address}</dd>
          <dd>{row.svlan}</dd>
        </Fragment>
      ))}
    </dl>
  )
}

function PairCard({ pair, startedAt, solo }: { pair: Pair; startedAt: string; solo: boolean }) {
  const [open, setOpen] = useState(false)
  const [todoOf, setTodoOf] = useState<number>()
  const progress = pair.progress
  const percent = pair.progress_percent
  const offTask = !solo && progress?.link_state === "off_task"
  const todoMember = pair.members.find((member) => member.student_id === todoOf)

  return (
    <article className="flex flex-col rounded-2xl bg-card shadow-card">
      <div className="p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="font-semibold">
                {solo ? "Задание" : `${isGroup(pair) ? "Группа" : "Пара"} ${pair.position}`}
                {pair.frequency_plan != null && (
                  <span
                    title={
                      solo
                        ? "Частотный план для назначенной роли"
                        : pair.plan_edited
                          ? "Значения плана изменены преподавателем для этой пары"
                          : "Частотный план пары: частоты и адреса станций в задании обучающихся"
                    }
                    className="ml-2 rounded-full bg-primary/10 px-2 py-0.5 align-middle text-[11px] font-semibold text-primary"
                  >
                    план № {pair.frequency_plan}
                    {pair.plan_edited && ", изменён"}
                  </span>
                )}
              </h3>
              {pair.completed_at && (
                <Badge
                  className="bg-success/12 text-success ring-1 ring-success/25 ring-inset"
                  variant="secondary"
                >
                  <CheckCircle2 />
                  Выполнено за {sinceStart(startedAt, pair.completed_at)}
                </Badge>
              )}
              {!solo && <LinkStateBadge state={progress?.link_state} />}
              {!solo && isJammed(pair) && (
                <Badge
                  className="bg-warning/12 text-foreground ring-1 ring-warning/30 ring-inset"
                  variant="secondary"
                  title="На частоте приёма передаёт другая пара или сам модем — см. «Что проверено»"
                >
                  <TriangleAlert className="text-warning" />
                  Частота занята
                </Badge>
              )}
            </div>
            <ul className="mt-1 space-y-0.5 text-sm text-muted-foreground">
              {pair.members.map((member) => (
                <MemberLine
                  key={member.student_id}
                  member={member}
                  open={todoOf === member.student_id}
                  onToggle={() =>
                    setTodoOf((current) =>
                      current === member.student_id ? undefined : member.student_id,
                    )
                  }
                />
              ))}
            </ul>
          </div>
          <div className="text-right">
            <div className="text-3xl font-semibold tabular">{percent}%</div>
            {pair.best_percent > percent && (
              <div className="text-[11px] text-muted-foreground">лучший {pair.best_percent}%</div>
            )}
            {pair.start_percent > 0 && (
              <div
                className="text-[11px] text-warning"
                title="Модемы не сбросили после прошлой группы: этот процент получен без работы"
              >
                на старте {pair.start_percent}%
              </div>
            )}
            {pair.suggested_grade != null && (
              <div className="mt-1 flex items-center justify-end gap-1.5 text-[11px] text-muted-foreground">
                предложено
                <GradeBadge value={pair.suggested_grade} size="sm" />
              </div>
            )}
          </div>
        </div>

        {todoMember && <MemberTodoList member={todoMember} />}

        <div className="mt-3 h-2 overflow-hidden rounded-full bg-muted">
          <div
            className={cn("h-full rounded-full transition-all duration-700", percentTone(percent))}
            style={{ width: `${percent}%` }}
          />
        </div>
        {progress && (
          <p className="mt-2 text-xs">
            <span className="text-muted-foreground">
              {progress.stage === "done" ? "" : "Следующий этап: "}
            </span>
            <span className="font-medium">{progress.stage_title}</span>
          </p>
        )}

        {progress && (
          <ol className="mt-3 flex gap-1" aria-label="Этапы">
            {progress.stages.map((stage) => (
              <li
                key={stage.key}
                title={`${stage.title}: ${stage.passed} из ${stage.total}`}
                className={cn(
                  "h-1.5 flex-1 rounded-full",
                  stage.passed === stage.total && !(offTask && stage.key === "link")
                    ? "bg-success"
                    : stage.passed > 0
                      ? "bg-warning"
                      : "bg-muted",
                )}
              />
            ))}
          </ol>
        )}

        {!solo && pair.assignment && <AssignmentTable assignment={pair.assignment} />}
        {!solo && pair.rm2_assignment && <Rm2AssignmentTable assignment={pair.rm2_assignment} />}
        {!solo && pair.rm3_assignment && <Rm3AssignmentTable assignment={pair.rm3_assignment} />}
      </div>

      <div className={cn("grid gap-px border-t bg-border", !solo && "grid-cols-2")}>
        {pair.modems.map((modem) => (
          <ModemTile
            key={modem.position}
            modem={modem}
            offTask={offTask}
            solo={solo}
            grade={pair.members.find((member) => member.student_id === modem.student_id)?.grade}
          />
        ))}
      </div>

      {progress && (
        <div className="border-t">
          <Button
            variant="ghost"
            className="h-10 w-full justify-between rounded-none rounded-b-2xl px-5 text-xs"
            onClick={() => setOpen((value) => !value)}
            aria-expanded={open}
          >
            {open ? "Скрыть проверки" : "Что проверено"}
            <ChevronDown className={cn("transition-transform", open && "rotate-180")} />
          </Button>
          {open && (
            <div className="space-y-4 px-5 pb-5">
              {progress.stages.map((stage) => (
                <StageDetails
                  key={stage.key}
                  stage={stage}
                  startedAt={startedAt}
                  offTask={offTask && stage.key === "link"}
                />
              ))}
            </div>
          )}
        </div>
      )}
    </article>
  )
}

/** Обучающийся пары: ФИО, процент по его модему и кнопка «что не доделал». */
function MemberLine({
  member,
  open,
  onToggle,
}: {
  member: Member
  open: boolean
  onToggle: () => void
}) {
  const left = member.todo.length
  return (
    <li className="flex items-center gap-2">
      <span className="truncate">{member.full_name}</span>
      <span
        className="shrink-0 text-xs font-semibold text-foreground tabular"
        title="Процент по проверкам модема этого студента"
      >
        {member.progress_percent}%
      </span>
      {left > 0 && (
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={open}
          title="Какие проверки модема этого обучающегося ещё не пройдены"
          className={cn(
            "inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium transition-colors",
            open
              ? "bg-warning/20 text-foreground"
              : "bg-warning/10 text-foreground/80 hover:bg-warning/20",
          )}
        >
          <ListTodo className="size-3 text-warning" />
          не доделал · {left}
        </button>
      )}
    </li>
  )
}

/** Что обучающийся не доделал: непройденные проверки его модема по этапам. */
function MemberTodoList({ member }: { member: Member }) {
  // Свой разбор вместо Map.groupBy: его нет в браузерах старше 2023 года.
  const stages = groupByStage(member.todo)
  return (
    <div className="mt-3 rounded-xl bg-warning/8 px-3 py-2.5 ring-1 ring-warning/25 ring-inset">
      <p className="text-xs font-semibold">{member.full_name}: что не доделано</p>
      <div className="mt-1.5 space-y-2">
        {stages.map(([stage, items]) => (
          <section key={stage}>
            <h4 className="text-[11px] font-medium text-muted-foreground">{stage}</h4>
            <ul className="mt-0.5 space-y-1">
              {items.map((item, index) => (
                <li key={index} className="flex gap-2 text-xs">
                  {item.no_data ? (
                    <CircleHelp className="mt-px size-3.5 shrink-0 text-muted-foreground" />
                  ) : (
                    <Circle className="mt-px size-3.5 shrink-0 text-warning" />
                  )}
                  <span className="min-w-0">
                    {item.title}
                    {item.hint && (
                      <span className="mt-0.5 block text-muted-foreground">{item.hint}</span>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  )
}

function groupByStage(todo: Member["todo"]): [string, Member["todo"]][] {
  const stages = new Map<string, Member["todo"]>()
  for (const item of todo) {
    stages.set(item.stage, [...(stages.get(item.stage) ?? []), item])
  }
  return [...stages]
}

function StageDetails({
  stage,
  startedAt,
  offTask,
}: {
  stage: Stage
  startedAt: string
  offTask: boolean
}) {
  const done = stage.passed === stage.total
  return (
    <section>
      <div className="flex items-baseline justify-between gap-2">
        <h4
          className={cn("text-sm font-medium", done && (offTask ? "text-warning" : "text-success"))}
        >
          {stage.title}
        </h4>
        <span className="shrink-0 text-[11px] text-muted-foreground">
          {stage.reached_at
            ? `${done ? "" : "было "}выполнено через ${sinceStart(startedAt, stage.reached_at)} · ${timeFormat.format(new Date(stage.reached_at))}`
            : stage.weight
              ? `${stage.weight} %`
              : "контроль, без процента"}
        </span>
      </div>
      {offTask && (
        <p className="mt-1 text-xs text-muted-foreground">
          Связь работает, но значения не из задания пары: что отличается — в проверках профиля и IP
          routing.
        </p>
      )}
      <ul className="mt-1.5 space-y-1">
        {stage.items.map((item) => {
          const Icon = item.ok
            ? CheckCircle2
            : item.ok === null
              ? CircleHelp
              : stage.passed
                ? CircleAlert
                : Circle
          return (
            <li key={item.key} className="flex gap-2 text-xs">
              <Icon
                className={cn(
                  "mt-px size-3.5 shrink-0",
                  item.ok
                    ? offTask
                      ? "text-warning"
                      : "text-success"
                    : item.ok === null
                      ? "text-muted-foreground"
                      : "text-warning",
                )}
              />
              <span className="min-w-0">
                <span className={cn(item.ok && "text-muted-foreground")}>{item.title}</span>
                {!item.ok && item.hint && (
                  <span className="mt-0.5 block text-muted-foreground">{item.hint}</span>
                )}
              </span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function ModemTile({
  modem,
  grade,
  offTask,
  solo,
}: {
  modem: PairModem
  grade?: number | null
  offTask: boolean
  solo: boolean
}) {
  const status = modem.status
  const online = modem.state === "online"
  return (
    <div className="min-w-0 bg-card px-4 py-3">
      {/* Название модема — целиком (переносится), роль — отдельной строкой, чтобы не сжимать его. */}
      <div className="flex items-start gap-1.5">
        <span
          className={cn(
            "mt-1.5 size-2 shrink-0 rounded-full",
            online
              ? "bg-success"
              : modem.state === "unknown"
                ? "bg-muted-foreground/50"
                : "bg-destructive",
          )}
        />
        <span className="min-w-0 flex-1 text-sm leading-5 font-medium break-words">
          {modem.title}
        </span>
        {modem.web_url && (
          <a
            href={modem.web_url}
            target="_blank"
            rel="noreferrer"
            className="mt-0.5 shrink-0 text-muted-foreground hover:text-primary"
            aria-label={`Веб-интерфейс «${modem.title}»`}
          >
            <ExternalLink className="size-3.5" />
          </a>
        )}
      </div>
      {modem.role && (
        <div className="mt-1 flex">
          <RoleBadge role={modem.role} />
        </div>
      )}
      <div className="mt-1 flex items-center gap-1.5 text-xs text-muted-foreground">
        <span className="truncate">
          {modem.student_name ?? (solo ? "Обучающийся не указан" : "ведёт напарник")}
        </span>
        {grade != null && (
          <span title="Оценка в журнале" className="shrink-0">
            <GradeBadge value={grade} size="sm" className="h-5 min-w-5 text-[11px]" />
          </span>
        )}
      </div>
      {modem.device_name && (
        <div
          className="mt-1 flex items-center gap-1 text-xs text-muted-foreground"
          title="Компьютер, с которого настраивают этот модем"
        >
          <Monitor className="size-3 shrink-0" />
          <span className="truncate">{modem.device_name}</span>
        </div>
      )}
      {online && status && !solo && (
        <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
          <Lamp on={status.modulator.is_up} offTask={offTask} label="MOD" />
          <Lamp
            on={status.demodulator.is_up}
            offTask={offTask}
            label={
              status.demodulator.is_up && status.demodulator.cn_db != null
                ? `DEM ${status.demodulator.cn_db.toFixed(1)} дБ`
                : "DEM"
            }
          />
        </div>
      )}
      {(!online || (!status && !solo)) && (
        <div className="mt-2 text-[11px] text-destructive">
          {modem.modem_id === null ? "модем удалён из справочника" : "нет связи с модемом"}
        </div>
      )}
    </div>
  )
}

function Lamp({ on, label, offTask }: { on: boolean; label: string; offTask: boolean }) {
  return (
    <span
      className={cn(
        "rounded-md px-1.5 py-0.5 font-semibold tracking-wide",
        on
          ? offTask
            ? "bg-warning/15 text-warning"
            : "bg-success/15 text-success"
          : "bg-muted text-muted-foreground",
      )}
    >
      {label.trim()}
    </span>
  )
}

function Tile({
  icon: Icon,
  label,
  value,
  className,
}: {
  icon: typeof Radio
  label: string
  value: string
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
