import "@xyflow/react/dist/style.css"

import {
  Background,
  BackgroundVariant,
  ConnectionMode,
  Controls,
  MarkerType,
  ReactFlow,
  useNodesState,
  type Connection,
  type Edge,
  type EdgeChange,
  type IsValidConnection,
  type ReactFlowInstance,
} from "@xyflow/react"
import {
  AlertCircle,
  ArrowDownUp,
  Eraser,
  History,
  Link2,
  LoaderCircle,
  Play,
  Plus,
  SatelliteDish,
  Save,
  Trash2,
  TriangleAlert,
  Users,
} from "lucide-react"
import { useQueryClient } from "@tanstack/react-query"
import { Fragment, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react"
import { Link, useNavigate, useParams, useSearchParams } from "react-router"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/ConfirmDialog"
import { EmptyState } from "@/components/EmptyState"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useTheme } from "@/components/theme-provider"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { useGroups } from "@/features/groups/api"
import { useModems, type Modem } from "@/features/modems/api"
import { errorText } from "@/lib/api/client"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import {
  groupStudentsQuery,
  modemGroupsQuery,
  modemLayoutQuery,
  useFrequencyPlans,
  useLabCatalog,
  useLabGroupStudents,
  useModemLayout,
  useStartLab,
  type ModemLayout,
  type PlanValues,
} from "../api"
import { HINT_MODES, type HintMode } from "../hintModes"
import { useLesson } from "@/features/lessons/api"
import {
  FIELD_ORDER,
  FIELD_TITLES,
  STATION_KEYS,
  STATION_TITLES,
  assignmentIssues,
  isFieldValid,
  setField,
  toAssignment,
  toForm,
  type AssignmentForm,
  type StationField,
  type StationKey,
} from "./assignment"
import { ModemNode, StudentNode, type ModemNodeType, type StudentNodeType } from "./nodes"
import { RoleBadge } from "./RoleBadge"
import {
  RM2_FIELD_TITLES,
  RM2_ROLE_FIELDS,
  RM2_ROLE_TITLES,
  RM2_ROLES,
  isRm2FieldValid,
  rm2Issues,
  setRm2Field,
  toRm2Assignment,
  toRm2Form,
  type Rm2Field,
  type Rm2Form,
  type Rm2Role,
} from "./rm2Assignment"
import {
  RM3_CARRIER_FIELDS,
  RM3_CARRIER_TITLES,
  RM3_CARRIERS,
  RM3_FIELD_TITLES,
  RM3_NODE_FIELDS,
  RM3_NODE_TITLES,
  RM3_NODES,
  isRm3FieldValid,
  rm3Issues,
  setRm3Field,
  toRm3Assignment,
  toRm3Form,
  type Rm3Carrier,
  type Rm3CarrierField,
  type Rm3Form,
  type Rm3Node,
  type Rm3NodeField,
} from "./rm3Assignment"
import {
  EMPTY_WIRING,
  ROLE_TITLES,
  assign,
  fromLayout,
  groupSize,
  link,
  linkGroups,
  linkInOrder,
  linkOf,
  modemsOf,
  moveToPlace,
  roleOf,
  seatInOrder,
  seatedStudent,
  summarize,
  swapRoles,
  unassign,
  unlink,
  type LabTopology,
  type Wiring,
} from "./wiring"

type AppNode = StudentNodeType | ModemNodeType

const nodeTypes = { student: StudentNode, modem: ModemNode }

// Среда связи: от неё зависят проверки трактов и то, слышат ли пары друг друга.
const LINK_MODES = [
  {
    value: "bus",
    medium: "bus",
    label: "Общая шина ПЧ: все модемы слышат всех, у каждой пары свои частоты",
    translation: 0,
  },
  {
    value: "cable",
    medium: "cable",
    label: "Кабель ПЧ внутри пары: пары друг друга не слышат",
    translation: 0,
  },
  {
    value: "satellite",
    medium: "satellite",
    label: "Через спутник, C-диапазон (сдвиг 2 325 МГц)",
    translation: 2_325_000,
  },
  {
    value: "custom",
    medium: "satellite",
    label: "Через спутник, свой сдвиг частоты",
    translation: undefined,
  },
] as const
type LinkMode = (typeof LINK_MODES)[number]["value"]

// Подсказка к схеме: какие роли выбрать в паре.
const ROLES_HINT: Partial<Record<LabTopology, string>> = {
  dama: " В каждой паре выберите центр (DAMA hub) и станцию (DAMA station) справа в «Парах».",
  r448tn:
    " В каждой паре выберите станцию № 1 и станцию № 2 справа в «Парах» — по номеру станции студент берёт частоты и адреса из задания.",
  p2mp: " Соединяйте модемы группы по одному от любого её модема. Роль каждого модема выбирается справа в «Группах».",
  star: " Соединяйте модемы группы по одному от любого её модема. Роль каждого модема выбирается справа в «Группах»: первый — центр, остальные — станции.",
}

const STUDENT_X = 0
const STUDENT_STEP = 64
const MODEM_X = 400
// С запасом под карточку с предупреждением в две строки.
const MODEM_STEP = 168

// Рассаживаем по алфавиту, «Ё» вместе с «Е» — как и в списке группы.
const byName = new Intl.Collator("ru").compare

function parseNodeId(id: string): { kind: "student" | "modem"; id: number } {
  return { kind: id.startsWith("s-") ? "student" : "modem", id: Number(id.slice(2)) }
}

// Режимы профиля, которые студенты настраивают в лабораторных СКРРСС (Р-448ТН — тоже SCPC modem).
const LAB_MODES = new Set([
  "SCPC modem",
  "DAMA hub",
  "DAMA inroute",
  "DAMA station",
  "MF hub",
  "Star station",
])

/**
 * Модем не сброшен после прошлой группы: запущен профиль SCPC или DAMA, заведены маршруты SVLAN
 * или уже есть связь. Пара на таком модеме получит процент без работы.
 */
function isConfigured(modem: Modem): boolean {
  const routes = modem.config?.routes ?? []
  return (
    LAB_MODES.has(modem.config?.active_profile?.mode ?? "") ||
    routes.some((route) => route.kind === "tx_map" || route.kind === "svlan_rx") ||
    modem.status?.demodulator.is_up === true
  )
}

function modemWarning(modem: Modem): string | undefined {
  if (modem.state === "offline") return "не отвечает"
  if (modem.state === "wrong_device") return "по адресу отвечает другой модем"
  if (isConfigured(modem)) {
    return "настроен с прошлого раза — сбросьте к заводским (Save/load → Load Factory default)"
  }
  return undefined
}

/** Пара модемов независимо от порядка: ключ её частотного плана. */
function pairKey(a: number, b: number) {
  return `${Math.min(a, b)}-${Math.max(a, b)}`
}

type FrequencyPlan = NonNullable<
  ReturnType<typeof useLabCatalog>["data"]
>[number]["frequency_plans"][number]

/** Одинаковые значения формы: план не правили. */
function sameValues(first: unknown, second: unknown) {
  return JSON.stringify(first) === JSON.stringify(second)
}

/**
 * Действия с планом пары или группы. План № 1 — по умолчанию на каждом рабочем месте, его не
 * меняют; поправленные значения можно сохранить новым планом или в выбранный план с № 2.
 */
function PlanActions({
  plan,
  edited,
  busy,
  onSaveNew,
  onOverwrite,
  onDelete,
}: {
  plan: number
  edited: boolean
  busy: boolean
  onSaveNew: () => void
  onOverwrite: () => void
  onDelete: () => void
}) {
  if (!edited && plan === 1) return null
  const buttonClass = "h-6 px-2 text-[11px]"
  return (
    <span className="mt-1 flex flex-wrap justify-end gap-1">
      {edited && (
        <Button
          variant="ghost"
          size="sm"
          className={buttonClass}
          disabled={busy}
          onClick={onSaveNew}
        >
          <Plus />
          Сохранить новым планом
        </Button>
      )}
      {edited && plan > 1 && (
        <Button
          variant="ghost"
          size="sm"
          className={buttonClass}
          disabled={busy}
          onClick={onOverwrite}
        >
          <Save />
          Сохранить в план № {plan}
        </Button>
      )}
      {!edited && plan > 1 && (
        <Button
          variant="ghost"
          size="sm"
          className={cn(buttonClass, "text-destructive hover:text-destructive")}
          disabled={busy}
          onClick={onDelete}
        >
          <Trash2 />
          Удалить план № {plan}
        </Button>
      )}
    </span>
  )
}

/** Частотный план пары РМ № 1: выбор плана подставляет значения, их можно поправить руками. */
function FrequencyPlanPicker({
  plans,
  value,
  form,
  pairNumber,
  actions,
  onPlanChange,
  onFieldChange,
}: {
  plans: FrequencyPlan[]
  value: number
  form: AssignmentForm
  pairNumber: number
  actions: ReactNode
  onPlanChange: (plan: number) => void
  onFieldChange: (station: StationKey, field: StationField, value: string) => void
}) {
  return (
    <span className="mt-1.5 block rounded-lg bg-card/70 px-2 py-1.5">
      <label className="flex items-center justify-between gap-2">
        <span className="font-medium">Частотный план</span>
        <select
          aria-label={`Частотный план пары ${pairNumber}`}
          value={value}
          onChange={(event) => onPlanChange(Number(event.target.value))}
          className="h-7 rounded-md border bg-background px-1.5 text-xs font-semibold"
        >
          {plans.map((item) => (
            <option key={item.number} value={item.number}>
              № {item.number}
            </option>
          ))}
        </select>
      </label>
      {actions}
      <span className="mt-1 grid grid-cols-[auto_minmax(0,1fr)_minmax(0,1fr)] items-center gap-x-1.5 gap-y-1 text-[11px] text-muted-foreground">
        <span />
        {STATION_KEYS.map((station) => (
          <span key={station}>{STATION_TITLES[station]}</span>
        ))}
        {FIELD_ORDER.map((field) => (
          <Fragment key={field}>
            <span className="whitespace-nowrap">{FIELD_TITLES[field]}</span>
            {STATION_KEYS.map((station) => (
              <input
                key={station}
                aria-label={`Пара ${pairNumber}, ${STATION_TITLES[station]}, ${FIELD_TITLES[field]}`}
                aria-invalid={!isFieldValid(field, form[station][field])}
                inputMode={field.endsWith("address") ? "decimal" : "numeric"}
                value={form[station][field]}
                onChange={(event) => onFieldChange(station, field, event.target.value)}
                className="h-6 w-full min-w-0 rounded border bg-background px-1 text-[11px] text-foreground tabular-nums outline-none focus-visible:ring-1 focus-visible:ring-ring aria-invalid:border-destructive aria-invalid:text-destructive"
              />
            ))}
          </Fragment>
        ))}
      </span>
    </span>
  )
}

/** План группы РМ № 2: выбор плана подставляет значения, их можно поправить руками. */
function Rm2PlanPicker({
  planNumbers,
  value,
  form,
  groupNumber,
  actions,
  onPlanChange,
  onFieldChange,
}: {
  planNumbers: number[]
  value: number
  form: Rm2Form
  groupNumber: number
  actions: ReactNode
  onPlanChange: (plan: number) => void
  onFieldChange: (role: Rm2Role, field: Rm2Field, value: string) => void
}) {
  return (
    <span className="mt-1.5 block rounded-lg bg-card/70 px-2 py-1.5">
      <label className="flex items-center justify-between gap-2">
        <span className="font-medium">Частотный план и адреса</span>
        <select
          aria-label={`План группы ${groupNumber}`}
          value={value}
          onChange={(event) => onPlanChange(Number(event.target.value))}
          className="h-7 rounded-md border bg-background px-1.5 text-xs font-semibold"
        >
          {planNumbers.map((number) => (
            <option key={number} value={number}>
              № {number}
            </option>
          ))}
        </select>
      </label>
      {actions}
      {RM2_ROLES.map((role) => (
        <span key={role} className="mt-1.5 block">
          <span className="block text-[11px] font-medium">{RM2_ROLE_TITLES[role]}</span>
          <span className="mt-0.5 grid grid-cols-2 gap-x-1.5 gap-y-1 text-[11px] text-muted-foreground">
            {RM2_ROLE_FIELDS[role].map((field) => (
              <label key={field} className="block min-w-0">
                <span className="block">{RM2_FIELD_TITLES[field]}</span>
                <input
                  aria-label={`Группа ${groupNumber}, ${RM2_ROLE_TITLES[role]}, ${RM2_FIELD_TITLES[field]}`}
                  aria-invalid={!isRm2FieldValid(field, form[role][field])}
                  inputMode={field.endsWith("address") ? "decimal" : "numeric"}
                  value={form[role][field] ?? ""}
                  onChange={(event) => onFieldChange(role, field, event.target.value)}
                  className="h-6 w-full min-w-0 rounded border bg-background px-1 text-[11px] text-foreground tabular-nums outline-none focus-visible:ring-1 focus-visible:ring-ring aria-invalid:border-destructive aria-invalid:text-destructive"
                />
              </label>
            ))}
          </span>
        </span>
      ))}
    </span>
  )
}

/** Одна строка полей плана РМ № 3: несущая или модем группы. */
function Rm3PlanRow<Field extends Rm3CarrierField | Rm3NodeField>({
  title,
  fields,
  values,
  groupNumber,
  onFieldChange,
}: {
  title: string
  fields: readonly Field[]
  values: Record<Field, string>
  groupNumber: number
  onFieldChange: (field: Field, value: string) => void
}) {
  return (
    <span className="mt-1.5 block">
      <span className="block text-[11px] font-medium">{title}</span>
      <span
        className={cn(
          "mt-0.5 grid gap-x-1.5 gap-y-1 text-[11px] text-muted-foreground",
          fields.length === 3 ? "grid-cols-3" : "grid-cols-2",
        )}
      >
        {fields.map((field) => (
          <label key={field} className="block min-w-0">
            <span className="block">{RM3_FIELD_TITLES[field]}</span>
            <input
              aria-label={`Группа ${groupNumber}, ${title}, ${RM3_FIELD_TITLES[field]}`}
              aria-invalid={!isRm3FieldValid(field, values[field])}
              inputMode={field.endsWith("address") ? "decimal" : "numeric"}
              value={values[field]}
              onChange={(event) => onFieldChange(field, event.target.value)}
              className="h-6 w-full min-w-0 rounded border bg-background px-1 text-[11px] text-foreground tabular-nums outline-none focus-visible:ring-1 focus-visible:ring-ring aria-invalid:border-destructive aria-invalid:text-destructive"
            />
          </label>
        ))}
      </span>
    </span>
  )
}

/** План группы РМ № 3: выбор плана подставляет значения, их можно поправить руками. */
function Rm3PlanPicker({
  planNumbers,
  value,
  form,
  groupNumber,
  actions,
  onPlanChange,
  onFieldChange,
}: {
  planNumbers: number[]
  value: number
  form: Rm3Form
  groupNumber: number
  actions: ReactNode
  onPlanChange: (plan: number) => void
  onFieldChange: (
    part: Rm3Carrier | Rm3Node,
    field: Rm3CarrierField | Rm3NodeField,
    value: string,
  ) => void
}) {
  return (
    <span className="mt-1.5 block rounded-lg bg-card/70 px-2 py-1.5">
      <label className="flex items-center justify-between gap-2">
        <span className="font-medium">Частотный план и адреса</span>
        <select
          aria-label={`План группы ${groupNumber}`}
          value={value}
          onChange={(event) => onPlanChange(Number(event.target.value))}
          className="h-7 rounded-md border bg-background px-1.5 text-xs font-semibold"
        >
          {planNumbers.map((number) => (
            <option key={number} value={number}>
              № {number}
            </option>
          ))}
        </select>
      </label>
      {actions}
      {RM3_CARRIERS.map((part) => (
        <Rm3PlanRow
          key={part}
          title={RM3_CARRIER_TITLES[part]}
          fields={RM3_CARRIER_FIELDS}
          values={form[part]}
          groupNumber={groupNumber}
          onFieldChange={(field, value) => onFieldChange(part, field, value)}
        />
      ))}
      {RM3_NODES.map((part) => (
        <Rm3PlanRow
          key={part}
          title={RM3_NODE_TITLES[part]}
          fields={RM3_NODE_FIELDS}
          values={form[part]}
          groupNumber={groupNumber}
          onFieldChange={(field, value) => onFieldChange(part, field, value)}
        />
      ))}
    </span>
  )
}

export function ModemLabSetupPage() {
  const { labKey } = useParams()
  const navigate = useNavigate()
  // Запуск РМ из практического занятия: группа и обучающиеся — из рассадки текущей смены на этом РМ.
  const [searchParams] = useSearchParams()
  const lessonId = Number(searchParams.get("lesson")) || undefined
  const { data: lesson } = useLesson(lessonId)
  const lessonSeated = useMemo(() => {
    const round = lesson?.rounds[lesson.rounds.length - 1]
    return round?.rms.find((rm) => rm.lab_key === labKey)?.students.map((s) => s.student_id)
  }, [lesson, labKey])
  const [hintMode, setHintMode] = useState<HintMode>()
  const currentHintMode = hintMode ?? lesson?.hint_mode ?? "training"
  const { resolvedTheme } = useTheme()
  const { data: catalog, isPending: catalogPending } = useLabCatalog()
  const lab = catalog?.find((item) => item.key === labKey)
  // Роли по месту в паре или группе — из каталога: DAMA — центр (DAMA hub) и станция (DAMA station),
  // Р-448ТН — станции № 1 и № 2, РМ № 2 и РМ № 3 — четыре роли группы. У scpc ролей нет.
  const roles = lab?.modem_roles.length ? lab.modem_roles : undefined
  // РМ № 2 и РМ № 3: не пара, а группа из нескольких модемов.
  const size = groupSize(roles)
  const isGroup = size > 2
  const pairWord = isGroup ? "Группа" : "Пара"
  const isDama = lab?.topology === "dama"
  const isStar = lab?.topology === "star"
  // Р-448ТН: частоты и адреса станций заданы заданием, среду связи выбирать не нужно.
  const fixedPlan = lab?.topology === "r448tn"
  // Занятие-заготовка: схему собрать можно, запустить нельзя.
  const planned = lab?.integration_status === "planned"
  const { data: groups } = useGroups()
  const [groupId, setGroupId] = useState<number>()
  const { data: students } = useLabGroupStudents(groupId, labKey, lessonId)
  const { data: modems, isPending: modemsPending } = useModems()
  const layout = useModemLayout(groupId, labKey)
  const startLab = useStartLab()
  const queryClient = useQueryClient()

  const [wiring, setWiring] = useState<Wiring>(EMPTY_WIRING)
  const [linkMode, setLinkMode] = useState<LinkMode>("bus")
  const [customShift, setCustomShift] = useState("")
  const [confirmStart, setConfirmStart] = useState(false)
  // РМ № 1–3: частотный план пары или группы, если преподаватель выбрал не план № 1.
  const [plans, setPlans] = useState<Record<string, number>>({})
  // РМ № 1: значения пары, если преподаватель их менял; иначе — значения её плана.
  const [forms, setForms] = useState<Record<string, AssignmentForm>>({})
  // РМ № 2: то же для группы, значения у неё свои.
  const [rm2Forms, setRm2Forms] = useState<Record<string, Rm2Form>>({})
  // РМ № 3: то же для группы РМ № 3.
  const [rm3Forms, setRm3Forms] = useState<Record<string, Rm3Form>>({})
  const frequencyPlans = useMemo(() => lab?.frequency_plans ?? [], [lab])
  const rm2Plans = useMemo(() => lab?.rm2_plans ?? [], [lab])
  const rm3Plans = useMemo(() => lab?.rm3_plans ?? [], [lab])
  // У РМ планы только одного из трёх видов: № 1 по умолчанию на каждом рабочем месте, дальше —
  // созданные преподавателем.
  const planNumbers = [...frequencyPlans, ...rm2Plans, ...rm3Plans].map((item) => item.number)
  const planCount = planNumbers.length
  // Выбранный план удалили — пара возвращается к плану № 1.
  const planOf = (a: number, b: number) => {
    const chosen = plans[pairKey(a, b)]
    return chosen !== undefined && planNumbers.includes(chosen) ? chosen : 1
  }
  const planValuesOf = <Plan extends { number: number }>(list: Plan[], a: number, b: number) =>
    list.find((item) => item.number === planOf(a, b)) ?? list[0]
  const formOf = (a: number, b: number): AssignmentForm | undefined => {
    const pool = planValuesOf(frequencyPlans, a, b)
    return forms[pairKey(a, b)] ?? (pool && toForm(pool))
  }
  const rm2FormOf = (a: number, b: number): Rm2Form | undefined => {
    const pool = planValuesOf(rm2Plans, a, b)
    return rm2Forms[pairKey(a, b)] ?? (pool && toRm2Form(pool))
  }
  const rm3FormOf = (a: number, b: number): Rm3Form | undefined => {
    const pool = planValuesOf(rm3Plans, a, b)
    return rm3Forms[pairKey(a, b)] ?? (pool && toRm3Form(pool))
  }
  // Создание, перезапись и удаление планов; удаление — через подтверждение.
  const planApi = useFrequencyPlans(labKey)
  const planBusy = planApi.create.isPending || planApi.update.isPending || planApi.remove.isPending
  const [planToDelete, setPlanToDelete] = useState<number>()

  function saveAsNewPlan(key: string, values: PlanValues, clearForm: () => void) {
    planApi.create.mutate(values, {
      onSuccess: ({ number }) => {
        setPlans((current) => ({ ...current, [key]: number }))
        clearForm()
        toast.success(`Создан частотный план № ${number}`)
      },
      onError: (error) => toast.error(errorText(error)),
    })
  }

  function overwritePlan(number: number, values: PlanValues, clearForm: () => void) {
    planApi.update.mutate(
      { number, assignment: values },
      {
        onSuccess: () => {
          clearForm()
          toast.success(`Частотный план № ${number} сохранён`)
        },
        onError: (error) => toast.error(errorText(error)),
      },
    )
  }

  function deletePlan(number: number) {
    planApi.remove.mutate(number, {
      onSuccess: () => {
        setPlanToDelete(undefined)
        toast.success(`Частотный план № ${number} удалён`)
      },
      onError: (error) => toast.error(errorText(error)),
    })
  }

  /**
   * Сменить роль модема в группе. План и правки группы хранятся по первым двум модемам: после смены
   * ролей они другие, поэтому выбранный план и введённые значения переезжают на новый ключ.
   */
  function changeRole(group: number[], modemId: number, place: number) {
    const from = group.indexOf(modemId)
    if (from < 0 || place === from || place >= group.length) return
    const next = [...group]
    next[from] = group[place]
    next[place] = modemId
    const before = pairKey(group[0], group[1])
    const after = pairKey(next[0], next[1])
    if (before !== after) {
      const rekey = <Value,>(state: Record<string, Value>) => {
        if (!(before in state)) return state
        const { [before]: moved, ...rest } = state
        return { ...rest, [after]: moved }
      }
      setPlans(rekey)
      setForms(rekey)
      setRm2Forms(rekey)
      setRm3Forms(rekey)
    }
    setWiring((current) => moveToPlace(current, modemId, place))
  }

  /** Кнопки плана пары или группы: `values` — её значения, `clearForm` — забыть ручные правки. */
  function planActions(
    key: string,
    plan: number,
    edited: boolean,
    values: () => PlanValues,
    clearForm: () => void,
  ) {
    return (
      <PlanActions
        plan={plan}
        edited={edited}
        busy={planBusy}
        onSaveNew={() => saveAsNewPlan(key, values(), clearForm)}
        onOverwrite={() => overwritePlan(plan, values(), clearForm)}
        onDelete={() => setPlanToDelete(plan)}
      />
    )
  }
  const [nodes, setNodes, onNodesChange] = useNodesState<AppNode>([])
  const [flow, setFlow] = useState<ReactFlowInstance<AppNode, Edge>>()

  const modemList = useMemo(() => modems ?? [], [modems])
  const studentList = useMemo(
    () =>
      [...(students ?? [])]
        .filter((student) => !lessonSeated || lessonSeated.includes(student.id))
        .sort((a, b) => byName(a.full_name, b.full_name)),
    [students, lessonSeated],
  )
  const modemIds = useMemo(() => modemList.map((modem) => modem.id), [modemList])
  const studentIds = useMemo(() => studentList.map((student) => student.id), [studentList])

  function applyLayout(data: ModemLayout, rosterIds: number[]) {
    setWiring(fromLayout(data, modemIds, rosterIds, roles))
    const saved: Record<string, number> = {}
    const savedForms: Record<string, AssignmentForm> = {}
    const savedRm2Forms: Record<string, Rm2Form> = {}
    const savedRm3Forms: Record<string, Rm3Form> = {}
    for (const pair of data.pairs) {
      const [a, b] = pair.modems
      if (!a || !b) continue
      const key = pairKey(a.modem_id, b.modem_id)
      if (pair.frequency_plan) saved[key] = pair.frequency_plan
      if (pair.assignment) savedForms[key] = toForm(pair.assignment)
      if (pair.rm2_assignment) savedRm2Forms[key] = toRm2Form(pair.rm2_assignment)
      if (pair.rm3_assignment) savedRm3Forms[key] = toRm3Form(pair.rm3_assignment)
    }
    setPlans(saved)
    setForms(savedForms)
    setRm2Forms(savedRm2Forms)
    setRm3Forms(savedRm3Forms)
    // Спутник со своим сдвигом подходит под «свой сдвиг»: у него translation не задан.
    const mode =
      LINK_MODES.find(
        (item) =>
          item.medium === data.link.medium &&
          (item.translation === undefined || item.translation === data.link.translation_khz),
      ) ?? LINK_MODES[0]
    setLinkMode(mode.value)
    if (mode.value === "custom") setCustomShift(String(data.link.translation_khz))
  }

  /** Выбор группы: схема прошлого запуска подставляется сама, её можно сразу поправить. */
  async function selectGroup(value: string) {
    const id = value ? Number(value) : undefined
    setGroupId(id)
    setWiring(EMPTY_WIRING)
    setPlans({})
    setForms({})
    setRm2Forms({})
    setRm3Forms({})
    if (id === undefined) return
    try {
      const [data, roster] = await Promise.all([
        queryClient.fetchQuery(modemLayoutQuery(id, labKey)),
        queryClient.fetchQuery(groupStudentsQuery(id, labKey, lessonId)),
      ])
      if (data.pairs.length)
        applyLayout(
          data,
          roster.map((student) => student.id),
        )
    } catch {
      // без прошлой схемы — собираем с нуля
    }
  }

  /**
   * Практическое занятие: его группа, модемы своего рабочего места (по названию «РМ № N · …») и обучающиеся смены за
   * ними по порядку. Пары без обучающихся не остаются: их нельзя запустить.
   */
  const lessonStarted = useRef(false)
  useEffect(() => {
    if (!lesson || !lessonSeated || !labKey || !lab || !modemIds.length || lessonStarted.current)
      return
    lessonStarted.current = true
    const workplace = lab.title.split(".")[0]?.trim() ?? ""
    setGroupId(lesson.group_id)
    void (async () => {
      let next = EMPTY_WIRING
      try {
        const groups = await queryClient.fetchQuery(modemGroupsQuery(labKey))
        const titleOf = (id: number) => modemList.find((modem) => modem.id === id)?.title ?? ""
        const own = groups.filter((group) => group.every((id) => titleOf(id).startsWith(workplace)))
        next = linkGroups(next, own.length ? own : groups.slice(0, 1), modemIds)
      } catch {
        next = linkInOrder(next, modemIds, size)
      }
      next = seatInOrder(next, lessonSeated, roles)
      const seated = next.links.filter((group) =>
        group.some((modem) => seatedStudent(next, modem, roles) !== undefined),
      )
      setWiring({ ...next, links: seated })
    })()
  }, [lesson, lessonSeated, labKey, lab, modemIds, modemList, queryClient, roles, size])

  /**
   * Модемы по рабочим местам аудитории: РМ № 1 — парами, РМ № 2 и № 3 — группами по 4, роли по
   * названиям модемов. Если сервер не ответил — по порядку справочника.
   */
  async function linkByWorkplaces() {
    try {
      if (!labKey) throw new Error("нет занятия")
      const groups = await queryClient.fetchQuery(modemGroupsQuery(labKey))
      setWiring((current) => linkGroups(current, groups, modemIds))
    } catch {
      setWiring((current) => linkInOrder(current, modemIds, size))
    }
  }

  const pairLabels = useMemo(() => {
    const labels = new Map<number, string>()
    wiring.links.forEach((group, index) => {
      for (const modem of group) labels.set(modem, `${pairWord} ${index + 1}`)
    })
    return labels
  }, [wiring.links, pairWord])

  // Узлы: данные пересобираются, а положение, размер и выделение остаются. Без размера схема заново
  // измеряет узел: при каждом опросе модемов (раз в 5 с) узлы и линии мигали, а точки пропадали.
  useEffect(() => {
    setNodes((previous) => {
      const kept = (id: string, fallback: { x: number; y: number }) => {
        const node = previous.find((item) => item.id === id)
        return {
          position: node?.position ?? fallback,
          measured: node?.measured,
          selected: node?.selected,
        }
      }
      const studentNodes: StudentNodeType[] = studentList.map((student, index) => {
        const seated = modemsOf(wiring, student.id, roles)
        return {
          ...kept(`s-${student.id}`, { x: STUDENT_X, y: index * STUDENT_STEP }),
          id: `s-${student.id}`,
          type: "student",
          data: {
            name: student.full_name,
            admitted: student.admitted,
            seat: seated.length
              ? seated.map((id) => modemList.find((m) => m.id === id)?.title).join("», «")
              : undefined,
          },
        }
      })
      const modemNodes: ModemNodeType[] = modemList.map((modem, index) => ({
        ...kept(`m-${modem.id}`, { x: MODEM_X, y: index * MODEM_STEP }),
        id: `m-${modem.id}`,
        type: "modem",
        data: {
          modem,
          pair: pairLabels.get(modem.id),
          role: roles ? roleOf(wiring, modem.id, roles) : undefined,
          warning: modemWarning(modem),
        },
      }))
      return [...studentNodes, ...modemNodes]
    })
  }, [studentList, modemList, wiring, pairLabels, roles, setNodes])

  // Студенты группы появляются после первого показа холста — вписываем схему заново.
  useEffect(() => {
    void flow?.fitView({ padding: 0.15 })
  }, [flow, studentList.length, modemList.length])

  const edges = useMemo<Edge[]>(() => {
    // На РМ № 2 видны оба модема студента; подтянувшийся без своей связи — пунктиром.
    const seats: Edge[] = Object.entries(wiring.assignments).flatMap(([student, own]) =>
      modemsOf(wiring, Number(student), roles).map((modem) => ({
        id: `a-${student}-${modem}`,
        source: `s-${student}`,
        sourceHandle: "out",
        target: `m-${modem}`,
        targetHandle: "student",
        type: "smoothstep",
        style: {
          stroke: "var(--primary)",
          strokeWidth: 2,
          strokeDasharray: own.includes(modem) ? undefined : "4 4",
        },
        markerEnd: { type: MarkerType.ArrowClosed, color: "var(--primary)" },
      })),
    )
    // В группе связи идут звездой от первого модема, подпись одна на группу.
    const pairs: Edge[] = wiring.links.flatMap(([first, ...others], index) =>
      others.map((other, position) => ({
        id: `l-${first}-${other}`,
        source: `m-${first}`,
        sourceHandle: "link",
        target: `m-${other}`,
        targetHandle: "link",
        type: "smoothstep",
        animated: true,
        label: position === 0 ? `${pairWord} ${index + 1}` : undefined,
        labelBgPadding: [6, 3] as [number, number],
        labelBgBorderRadius: 6,
        labelStyle: { fontSize: 11, fontWeight: 600 },
        style: { stroke: "var(--success)", strokeWidth: 2.5 },
      })),
    )
    return [...seats, ...pairs]
  }, [wiring, pairWord, roles])

  const isValidConnection = useCallback<IsValidConnection>((connection) => {
    if (!connection.source || !connection.target || connection.source === connection.target) {
      return false
    }
    const kinds = [parseNodeId(connection.source).kind, parseNodeId(connection.target).kind]
    return kinds.includes("modem") // студент со студентом не соединяется
  }, [])

  const onConnect = useCallback(
    (connection: Connection) => {
      const source = parseNodeId(connection.source)
      const target = parseNodeId(connection.target)
      if (source.kind === "modem" && target.kind === "modem") {
        setWiring((current) => link(current, source.id, target.id, size))
      } else if (source.kind !== target.kind) {
        const student = source.kind === "student" ? source : target
        const modem = source.kind === "modem" ? source : target
        setWiring((current) => assign(current, student.id, modem.id, roles))
      }
    },
    [size, roles],
  )

  const removeEdge = useCallback(
    (id: string) => {
      const [kind, first, second] = id.split("-")
      setWiring((current) =>
        kind === "a"
          ? unassign(current, Number(first), Number(second), roles)
          : unlink(current, Number(first), Number(second)),
      )
    },
    [roles],
  )

  const onEdgesChange = useCallback(
    (changes: EdgeChange[]) => {
      for (const change of changes) if (change.type === "remove") removeEdge(change.id)
    },
    [removeEdge],
  )

  const summary = useMemo(
    () =>
      summarize(
        wiring,
        modemList.map((modem) => ({
          id: modem.id,
          title: modem.title,
          warning: modemWarning(modem),
        })),
        studentList,
        roles,
      ),
    [wiring, modemList, studentList, roles],
  )
  // Р-448ТН и РМ № 2: отправляем настройки связи по умолчанию — проверки идут по значениям задания.
  const mode =
    fixedPlan || isGroup
      ? LINK_MODES[0]
      : (LINK_MODES.find((item) => item.value === linkMode) ?? LINK_MODES[0])
  const translation = mode.value === "custom" ? Number(customShift) : (mode.translation ?? 0)
  const shiftInvalid = !Number.isInteger(translation) || translation < 0 || translation > 20_000_000
  // Модемы пар, которые не сбросили после прошлой группы: начать можно, но только осознанно.
  const configured = modemList.filter((modem) => linkOf(wiring, modem.id) && isConfigured(modem))
  // Студенты пар без сданного теста-допуска: начать можно, но только осознанно.
  const assignedIds = new Set(
    summary.pairs.flatMap((pair) => pair.modems.map((slot) => slot.student_id)),
  )
  const notAdmitted = studentList.filter(
    (student) => student.admitted === false && assignedIds.has(student.id),
  )
  const notAdmittedNames = notAdmitted.map((student) => student.full_name).join(", ")
  // РМ № 1: ошибки ввода, несущие пары, которые не сходятся, и пары, мешающие друг другу.
  const firstPlan = frequencyPlans[0]
  const planIssues = firstPlan
    ? assignmentIssues(
        wiring.links.flatMap(([a, b], index) => {
          const form = formOf(a, b)
          return form ? [{ pair: index + 1, form }] : []
        }),
        firstPlan.station1.tx_khz + firstPlan.station2.rx_khz,
      )
    : []
  // РМ № 2: то же для групп.
  const firstRm2Plan = rm2Plans[0]
  const rm2PlanIssues = firstRm2Plan
    ? rm2Issues(
        wiring.links.flatMap(([a, b], index) => {
          const form = rm2FormOf(a, b)
          return form ? [{ group: index + 1, form }] : []
        }),
        firstRm2Plan.hub.tx_khz + firstRm2Plan.station1.rx_khz,
      )
    : []
  // РМ № 3: то же для групп; несущая сходится, если TX − RX равно разности LO.
  const rm3PlanIssues = rm3Plans.length
    ? rm3Issues(
        wiring.links.flatMap(([a, b], index) => {
          const form = rm3FormOf(a, b)
          return form ? [{ group: index + 1, form }] : []
        }),
      )
    : []
  const issues = [...summary.issues, ...planIssues, ...rm2PlanIssues, ...rm3PlanIssues]
  const errors = issues.filter((issue) => issue.level === "error")

  function start() {
    if (!lab || groupId === undefined) return
    startLab.mutate(
      {
        lab_key: lab.key,
        group_id: groupId,
        pairs: [],
        // Пары без ошибок идут в том же порядке, что и связи схемы: план — по связи.
        modem_pairs: summary.pairs.map((pair, index) => {
          const [a, b] = wiring.links[index] ?? [0, 0]
          const form = formOf(a, b)
          const rm2Form = rm2FormOf(a, b)
          const rm3Form = rm3FormOf(a, b)
          return {
            ...pair,
            frequency_plan: planCount ? planOf(a, b) : null,
            assignment: form ? toAssignment(form) : null,
            rm2_assignment: rm2Form ? toRm2Assignment(rm2Form) : null,
            rm3_assignment: rm3Form ? toRm3Assignment(rm3Form) : null,
          }
        }),
        link: { medium: mode.medium, translation_khz: translation },
        allow_without_admission: notAdmitted.length > 0,
        hint_mode: currentHintMode,
        lesson_id: lessonId ?? null,
      },
      {
        onSuccess: (launch) => {
          toast.success("РМ запущено")
          navigate(`/labs/launches/${launch.id}`)
        },
        onError: (error) => toast.error(errorText(error)),
      },
    )
  }

  if (catalogPending || modemsPending) return <InlineLoader />
  if (!lab) return <p className="text-sm text-destructive">Рабочее место не найдено.</p>

  return (
    <>
      <PageHeader
        back={
          lessonId
            ? { to: `/plans/${lessonId}`, label: "К практическому занятию" }
            : { to: "/labs", label: "К рабочим местам" }
        }
        title={isGroup ? "Схема группы" : "Схема пары"}
        tag={<DisciplineTag discipline={lab.discipline} />}
        description={`${lab.title}. Протяните связь от студента к модему, за которым он сидит, а затем соедините модемы ${isGroup ? `в группу из ${size}` : "в пары"} — точкой справа у модема.${ROLES_HINT[lab.topology ?? "scpc"] ?? ""}`}
      />

      {!modemList.length ? (
        <EmptyState
          icon={SatelliteDish}
          title="Сначала добавьте модемы"
          description="Схема строится из модемов справочника. Добавьте модемы аудитории один раз — дальше они будут здесь."
          actions={
            <Button asChild>
              <Link to="/modems">Открыть «Модемы»</Link>
            </Button>
          }
        />
      ) : (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
          <section className="min-w-0 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <select
                value={groupId ?? ""}
                disabled={lessonId !== undefined}
                title={
                  lessonId !== undefined
                    ? "Группа и обучающиеся — из практического занятия"
                    : undefined
                }
                onChange={(event) => void selectGroup(event.target.value)}
                className="h-9 min-w-48 rounded-lg border bg-background px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
                aria-label="Группа"
              >
                <option value="">Выберите группу</option>
                {groups?.map((group) => (
                  <option key={group.id} value={group.id}>
                    Группа {group.name} ·{" "}
                    {pluralize(group.student_count, ["студент", "студента", "студентов"])}
                  </option>
                ))}
              </select>
              <Button
                variant="outline"
                size="sm"
                disabled={!layout.data?.pairs.length}
                onClick={() => layout.data && applyLayout(layout.data, studentIds)}
              >
                <History />
                Как в прошлый раз
              </Button>
              <Button variant="outline" size="sm" onClick={() => void linkByWorkplaces()}>
                <Link2 />
                {isGroup ? `Модемы группами по ${size}` : "Модемы попарно"}
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={!studentList.length || !wiring.links.length}
                onClick={() => setWiring((current) => seatInOrder(current, studentIds, roles))}
              >
                <Users />
                Рассадить по списку
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setWiring(EMPTY_WIRING)}>
                <Eraser />
                Очистить
              </Button>
            </div>

            <div className="h-[620px] overflow-hidden rounded-2xl border bg-muted/20">
              <ReactFlow<AppNode>
                nodes={nodes}
                edges={edges}
                nodeTypes={nodeTypes}
                onNodesChange={onNodesChange}
                onEdgesChange={onEdgesChange}
                onConnect={onConnect}
                onInit={setFlow}
                onEdgeDoubleClick={(_event, edge) => removeEdge(edge.id)}
                isValidConnection={isValidConnection}
                connectionMode={ConnectionMode.Loose}
                colorMode={resolvedTheme}
                deleteKeyCode={["Backspace", "Delete"]}
                fitView
                fitViewOptions={{ padding: 0.15 }}
                minZoom={0.3}
                proOptions={{ hideAttribution: true }}
              >
                <Background variant={BackgroundVariant.Dots} gap={18} size={1.2} />
                <Controls showInteractive={false} />
              </ReactFlow>
            </div>
            <p className="text-xs text-muted-foreground">
              {groupId === undefined
                ? "Выберите группу — слева появятся её студенты."
                : "Удалить связь: выделите её и нажмите Delete или щёлкните по ней дважды. Карточки можно перетаскивать."}
            </p>
          </section>

          <aside className="space-y-4">
            <section className="rounded-2xl bg-card p-4 shadow-card">
              <h2 className="text-sm font-semibold">Как связаны модемы</h2>
              {fixedPlan ? (
                <p className="mt-1 text-xs text-muted-foreground">
                  Частоты, адреса и SVLAN станций подставляются из частотного плана, их можно
                  поправить в паре справа. Среду связи выбирать не нужно: сервер сверяет настройки
                  модема с заданием для его номера станции.
                </p>
              ) : isStar ? (
                <p className="mt-1 text-xs text-muted-foreground">
                  Частоты, адреса и SVLAN заданы эталонным планом, среду связи выбирать не нужно.
                  Один обучающийся ведёт центр, другой — все три станции: приложение само определит,
                  за каким компьютером какая станция.
                </p>
              ) : isGroup ? (
                <p className="mt-1 text-xs text-muted-foreground">
                  Частоты, адреса и SVLAN подставляются из плана, их можно поправить в группе
                  справа. Среду связи выбирать не нужно: сервер сверяет настройки модема с заданием
                  для его роли. Один обучающийся ведёт центр и inroute, другой — обе станции.
                </p>
              ) : (
                <p className="mt-1 text-xs text-muted-foreground">
                  От этого зависит, как сравниваются частоты передачи одного модема и приёма
                  другого.
                </p>
              )}
              {!fixedPlan && !isGroup && (
                <div className="mt-3 space-y-2">
                  {LINK_MODES.map((mode) => (
                    <label key={mode.value} className="flex items-start gap-2 text-sm">
                      <input
                        type="radio"
                        name="link-mode"
                        className="mt-1 accent-primary"
                        checked={linkMode === mode.value}
                        onChange={() => setLinkMode(mode.value)}
                      />
                      {mode.label}
                    </label>
                  ))}
                  {linkMode === "custom" && (
                    <div className="pl-6">
                      <Input
                        inputMode="numeric"
                        placeholder="Сдвиг, кГц"
                        value={customShift}
                        onChange={(event) => setCustomShift(event.target.value.trim())}
                        aria-invalid={shiftInvalid}
                      />
                      <p className="mt-1 text-xs text-muted-foreground">
                        Частота передачи минус частота приёма на транспондере, в кГц
                      </p>
                    </div>
                  )}
                </div>
              )}
            </section>

            <section className="rounded-2xl bg-card p-4 shadow-card">
              <h2 className="text-sm font-semibold">
                {isGroup ? "Группы" : "Пары"}{" "}
                {summary.pairs.length ? `· ${summary.pairs.length}` : ""}
              </h2>
              {summary.pairs.length ? (
                <ol className="mt-3 space-y-2">
                  {wiring.links.map((group, index) => {
                    const [a, b] = group
                    const seats = group.map((modemId) => ({
                      modem: modemList.find((item) => item.id === modemId),
                      student: studentList.find(
                        (item) => item.id === seatedStudent(wiring, modemId, roles),
                      ),
                    }))
                    if (group.length !== size || seats.every((seat) => !seat.student)) return null
                    const form = formOf(a, b)
                    const rm2Form = rm2FormOf(a, b)
                    const rm3Form = rm3FormOf(a, b)
                    return (
                      <li
                        key={group.join("-")}
                        className="rounded-xl bg-muted/40 px-3 py-2 text-xs"
                      >
                        <span className="flex items-center justify-between gap-2">
                          <span className="font-semibold">
                            {pairWord} {index + 1}
                          </span>
                          {roles && !isGroup && (
                            <Button
                              variant="ghost"
                              size="sm"
                              className="-my-1 h-6 px-2 text-[11px]"
                              onClick={() => setWiring((current) => swapRoles(current, a))}
                            >
                              <ArrowDownUp />
                              Поменять роли
                            </Button>
                          )}
                        </span>
                        {form && (
                          <FrequencyPlanPicker
                            plans={frequencyPlans}
                            value={planOf(a, b)}
                            form={form}
                            pairNumber={index + 1}
                            actions={planActions(
                              pairKey(a, b),
                              planOf(a, b),
                              !!forms[pairKey(a, b)] &&
                                !sameValues(
                                  form,
                                  toForm(planValuesOf(frequencyPlans, a, b) ?? toAssignment(form)),
                                ),
                              () => toAssignment(form),
                              () => setForms(({ [pairKey(a, b)]: _dropped, ...rest }) => rest),
                            )}
                            onPlanChange={(plan) => {
                              const key = pairKey(a, b)
                              setPlans((current) => ({ ...current, [key]: plan }))
                              // Новый план подставляет свои значения вместо прежних правок.
                              setForms(({ [key]: _dropped, ...rest }) => rest)
                            }}
                            onFieldChange={(station, field, value) =>
                              setForms((current) => ({
                                ...current,
                                [pairKey(a, b)]: setField(form, station, field, value),
                              }))
                            }
                          />
                        )}
                        {rm2Form && (
                          <Rm2PlanPicker
                            planNumbers={planNumbers}
                            value={planOf(a, b)}
                            form={rm2Form}
                            groupNumber={index + 1}
                            actions={planActions(
                              pairKey(a, b),
                              planOf(a, b),
                              !!rm2Forms[pairKey(a, b)] &&
                                !sameValues(
                                  rm2Form,
                                  toRm2Form(
                                    planValuesOf(rm2Plans, a, b) ?? toRm2Assignment(rm2Form),
                                  ),
                                ),
                              () => toRm2Assignment(rm2Form),
                              () => setRm2Forms(({ [pairKey(a, b)]: _dropped, ...rest }) => rest),
                            )}
                            onPlanChange={(plan) => {
                              const key = pairKey(a, b)
                              setPlans((current) => ({ ...current, [key]: plan }))
                              // Новый план подставляет свои значения вместо прежних правок.
                              setRm2Forms(({ [key]: _dropped, ...rest }) => rest)
                            }}
                            onFieldChange={(role, field, value) =>
                              setRm2Forms((current) => ({
                                ...current,
                                [pairKey(a, b)]: setRm2Field(rm2Form, role, field, value),
                              }))
                            }
                          />
                        )}
                        {rm3Form && (
                          <Rm3PlanPicker
                            planNumbers={planNumbers}
                            value={planOf(a, b)}
                            form={rm3Form}
                            groupNumber={index + 1}
                            actions={planActions(
                              pairKey(a, b),
                              planOf(a, b),
                              !!rm3Forms[pairKey(a, b)] &&
                                !sameValues(
                                  rm3Form,
                                  toRm3Form(
                                    planValuesOf(rm3Plans, a, b) ?? toRm3Assignment(rm3Form),
                                  ),
                                ),
                              () => toRm3Assignment(rm3Form),
                              () => setRm3Forms(({ [pairKey(a, b)]: _dropped, ...rest }) => rest),
                            )}
                            onPlanChange={(plan) => {
                              const key = pairKey(a, b)
                              setPlans((current) => ({ ...current, [key]: plan }))
                              // Новый план подставляет свои значения вместо прежних правок.
                              setRm3Forms(({ [key]: _dropped, ...rest }) => rest)
                            }}
                            onFieldChange={(part, field, value) =>
                              setRm3Forms((current) => ({
                                ...current,
                                [pairKey(a, b)]: setRm3Field(rm3Form, part, field, value),
                              }))
                            }
                          />
                        )}
                        {seats.map(({ modem, student }, position) => (
                          // Название модема — целиком, студент — строкой ниже: так ничего не обрезается.
                          <span key={modem?.id} className="mt-1.5 flex items-start gap-2">
                            {roles &&
                              (isGroup && modem ? (
                                <select
                                  aria-label={`Роль модема «${modem.title}»`}
                                  value={position}
                                  onChange={(event) => {
                                    // Читаем сразу: к обновлению состояния React вернёт старое значение.
                                    const place = Number(event.target.value)
                                    changeRole(group, modem.id, place)
                                  }}
                                  className="h-6 shrink-0 rounded-md border bg-background px-1 text-[11px] font-semibold"
                                >
                                  {roles.map((role, place) => (
                                    <option key={role} value={place}>
                                      {ROLE_TITLES[role]}
                                    </option>
                                  ))}
                                </select>
                              ) : (
                                <RoleBadge
                                  role={roles[position]}
                                  className="min-w-16 shrink-0 text-center"
                                />
                              ))}
                            <span className="min-w-0 flex-1">
                              <span className="block font-medium break-words">{modem?.title}</span>
                              <span className="block break-words text-muted-foreground">
                                {student?.full_name ?? "ведёт напарник"}
                              </span>
                            </span>
                          </span>
                        ))}
                        {isDama && seats[1].modem?.serial_number && (
                          <span className="mt-1 block text-muted-foreground">
                            В Return channel центра: серийный номер станции{" "}
                            <span className="font-mono">
                              {seats[1].modem.serial_number.slice(-5)}
                            </span>
                          </span>
                        )}
                      </li>
                    )
                  })}
                </ol>
              ) : (
                <p className="mt-2 text-xs text-muted-foreground">
                  {isGroup ? "Пока ни одной готовой группы." : "Пока ни одной готовой пары."}
                </p>
              )}
            </section>

            {issues.length > 0 && (
              <ul className="space-y-1.5">
                {issues.map((issue) => (
                  <li
                    key={issue.text}
                    className={cn(
                      "flex gap-2 rounded-xl px-3 py-2 text-xs",
                      issue.level === "error"
                        ? "bg-destructive/8 text-destructive"
                        : "bg-warning/12 text-foreground",
                    )}
                  >
                    {issue.level === "error" ? (
                      <AlertCircle className="mt-px size-3.5 shrink-0" />
                    ) : (
                      <TriangleAlert className="mt-px size-3.5 shrink-0 text-warning" />
                    )}
                    {issue.text}
                  </li>
                ))}
              </ul>
            )}

            {notAdmitted.length > 0 && (
              <div
                role="status"
                className="flex gap-2.5 rounded-xl border border-warning/40 bg-warning/12 px-3 py-2.5 text-xs text-foreground"
              >
                <TriangleAlert className="mt-px size-4 shrink-0 text-warning" />
                <div className="space-y-1">
                  <p className="font-semibold">
                    Не сдан тест-допуск ({notAdmitted.length}): {notAdmittedNames}
                  </p>
                  <p className="text-muted-foreground">
                    Запустить РМ можно — они будут допущены без теста.
                  </p>
                </div>
              </div>
            )}

            <section className="rounded-2xl bg-card p-4 shadow-card">
              <h2 className="text-sm font-semibold">Режим подсказок</h2>
              <p className="mt-1 text-xs text-muted-foreground">
                {lesson
                  ? `Практическое занятие, смена ${lesson.current_round}: обучающиеся этого РМ по рассадке.`
                  : "Что обучающийся видит в задании. Режим можно сменить и во время работы."}
              </p>
              <div className="mt-3 space-y-2">
                {HINT_MODES.map((item) => (
                  <label key={item.value} className="flex items-start gap-2 text-sm">
                    <input
                      type="radio"
                      name="hint-mode"
                      className="mt-1 accent-primary"
                      checked={currentHintMode === item.value}
                      onChange={() => setHintMode(item.value)}
                    />
                    <span>
                      <span className="block font-medium">{item.label}</span>
                      <span className="block text-xs text-muted-foreground">
                        {item.description}
                      </span>
                    </span>
                  </label>
                ))}
              </div>
            </section>

            {planned && (
              <p
                role="status"
                className="rounded-xl border border-warning/40 bg-warning/12 px-3 py-2.5 text-xs text-foreground"
              >
                Занятие в разработке: схему можно собрать, но запустить его пока нельзя.
              </p>
            )}

            <Button
              className="w-full"
              size="lg"
              disabled={
                planned ||
                groupId === undefined ||
                !summary.pairs.length ||
                errors.length > 0 ||
                shiftInvalid ||
                startLab.isPending
              }
              onClick={() =>
                configured.length || notAdmitted.length ? setConfirmStart(true) : start()
              }
            >
              {startLab.isPending ? <LoaderCircle className="animate-spin" /> : <Play />}
              Запустить РМ
            </Button>
          </aside>
        </div>
      )}

      <ConfirmDialog
        open={planToDelete !== undefined}
        onOpenChange={(open) => !open && setPlanToDelete(undefined)}
        title={`Удалить частотный план № ${planToDelete ?? ""}?`}
        description="Пары и группы, где он выбран, перейдут на план № 1. Уже запущенные РМ не изменятся: их значения сохранены."
        confirmLabel="Удалить"
        destructive
        pending={planApi.remove.isPending}
        onConfirm={() => planToDelete !== undefined && deletePlan(planToDelete)}
      />
      <ConfirmDialog
        open={confirmStart}
        onOpenChange={setConfirmStart}
        title={configured.length ? "Модемы не сброшены" : "Не сдан тест-допуск"}
        description={
          <div className="space-y-2">
            {configured.length > 0 && (
              <p>
                {configured.map((modem) => `«${modem.title}»`).join(", ")} остались настроенными
                после прошлой группы: пара получит процент без работы. Сбросьте их (Save/load → Load
                Factory default) или начните всё равно — процент на старте будет виден на дашборде.
              </p>
            )}
            {notAdmitted.length > 0 && (
              <p>
                {notAdmittedNames} не сдали тест-допуск к этому РМ. Начать всё равно — они будут
                допущены без теста.
              </p>
            )}
          </div>
        }
        confirmLabel="Начать всё равно"
        onConfirm={() => {
          setConfirmStart(false)
          start()
        }}
      />
    </>
  )
}
