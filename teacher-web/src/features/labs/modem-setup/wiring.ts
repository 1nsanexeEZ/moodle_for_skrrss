import type { Schemas } from "@/lib/api/client"

/**
 * Схема лабораторной с модемами: какой студент работает на каком модеме и какие модемы
 * соединены в пару «точка-точка». На модеме не больше одного студента, модем — не больше чем
 * в одной паре, поэтому в подгруппе максимум два человека.
 */
export type Wiring = {
  /** studentId → modemId */
  assignments: Record<number, number>
  /**
   * Пары модемов в порядке создания: [модем A, модем B]. В DAMA A — центр, B — станция;
   * в Р-448ТН A — станция № 1, B — станция № 2.
   */
  links: [number, number][]
}

export type ModemRole = NonNullable<Schemas["LabModemSlotIn"]["role"]>

export type LabTopology = NonNullable<Schemas["LabCatalogEntryOut"]["topology"]>

export const ROLE_TITLES: Record<ModemRole, string> = {
  hub: "Центр",
  station: "Станция",
  station1: "Станция № 1",
  station2: "Станция № 2",
}

export type PairRoles = readonly [ModemRole, ModemRole]

/**
 * Роли модемов пары по топологии лабораторной: первый модем пары получает первую роль.
 * У scpc модемы равны — ролей нет.
 */
export const PAIR_ROLES: Partial<Record<LabTopology, PairRoles>> = {
  dama: ["hub", "station"],
  r448tn: ["station1", "station2"],
}

/** Роли, с которыми модем встаёт в паре первым. */
const FIRST_ROLES = new Set<ModemRole>(["hub", "station1"])

export const EMPTY_WIRING: Wiring = { assignments: {}, links: [] }

export type ModemPairDraft = Schemas["LabModemPairIn"]

export function studentOf(wiring: Wiring, modemId: number): number | undefined {
  const entry = Object.entries(wiring.assignments).find(([, modem]) => modem === modemId)
  return entry ? Number(entry[0]) : undefined
}

export function linkOf(wiring: Wiring, modemId: number): [number, number] | undefined {
  return wiring.links.find(([a, b]) => a === modemId || b === modemId)
}

/** Посадить студента за модем. Прежний студент этого модема освобождается. */
export function assign(wiring: Wiring, studentId: number, modemId: number): Wiring {
  const assignments = Object.fromEntries(
    Object.entries(wiring.assignments).filter(
      ([student, modem]) => modem !== modemId && Number(student) !== studentId,
    ),
  ) as Record<number, number>
  assignments[studentId] = modemId
  return { ...wiring, assignments }
}

export function unassign(wiring: Wiring, studentId: number): Wiring {
  const assignments = { ...wiring.assignments }
  delete assignments[studentId]
  return { ...wiring, assignments }
}

/** Соединить два модема в пару. Их прежние пары распадаются. */
export function link(wiring: Wiring, a: number, b: number): Wiring {
  if (a === b) return wiring
  const links = wiring.links.filter(([x, y]) => ![a, b].includes(x) && ![a, b].includes(y))
  return { ...wiring, links: [...links, [a, b]] }
}

/** Роль модема по его месту в паре: в DAMA первый — центр, в Р-448ТН — станция № 1. */
export function roleOf(wiring: Wiring, modemId: number, roles: PairRoles): ModemRole | undefined {
  const pair = linkOf(wiring, modemId)
  if (!pair) return undefined
  return pair[0] === modemId ? roles[0] : roles[1]
}

/** Поменять роли в паре местами: центр и станцию DAMA, станции № 1 и № 2 Р-448ТН. */
export function swapRoles(wiring: Wiring, modemId: number): Wiring {
  return {
    ...wiring,
    links: wiring.links.map(([a, b]) => (a === modemId || b === modemId ? [b, a] : [a, b])),
  }
}

export function unlink(wiring: Wiring, a: number, b: number): Wiring {
  return {
    ...wiring,
    links: wiring.links.filter(([x, y]) => !((x === a && y === b) || (x === b && y === a))),
  }
}

/** Модемы по порядку попарно: 1↔2, 3↔4, … (среди свободных модемов). */
export function linkInOrder(wiring: Wiring, modemIds: number[]): Wiring {
  const free = modemIds.filter((id) => !linkOf(wiring, id))
  let next = wiring
  for (let index = 0; index + 1 < free.length; index += 2) {
    next = link(next, free[index], free[index + 1])
  }
  return next
}

/** Свободных студентов по алфавиту — за свободные модемы в парах, по порядку пар. */
export function seatInOrder(wiring: Wiring, studentIds: number[]): Wiring {
  const freeStudents = studentIds.filter((id) => wiring.assignments[id] === undefined)
  const freeModems = wiring.links.flat().filter((modem) => studentOf(wiring, modem) === undefined)
  let next = wiring
  freeModems.forEach((modem, index) => {
    if (index < freeStudents.length) next = assign(next, freeStudents[index], modem)
  })
  return next
}

export type WiringIssue = { level: "error" | "warning"; text: string }

export type WiringSummary = {
  pairs: ModemPairDraft[]
  issues: WiringIssue[]
}

type Named = { id: number; title: string }

/**
 * Пары для запуска и то, что мешает его начать (error) или стоит проверить (warning).
 * `roles` — роли пары (DAMA, Р-448ТН): каждому модему передаётся роль по его месту в паре.
 */
export function summarize(
  wiring: Wiring,
  modems: (Named & { warning?: string })[],
  students: { id: number; full_name: string }[],
  roles?: PairRoles,
): WiringSummary {
  const title = (id: number) => modems.find((modem) => modem.id === id)?.title ?? `модем ${id}`
  const issues: WiringIssue[] = []
  const pairs: ModemPairDraft[] = []

  wiring.links.forEach(([a, b], index) => {
    const slots = [a, b].map((modem) => ({ modem_id: modem, student_id: studentOf(wiring, modem) }))
    if (slots.every((slot) => slot.student_id === undefined)) {
      issues.push({
        level: "error",
        text: `Пара ${index + 1} (${title(a)} ↔ ${title(b)}): посадите за модемы хотя бы одного студента`,
      })
      return
    }
    pairs.push({
      modems: slots.map((slot, position) => ({
        modem_id: slot.modem_id,
        student_id: slot.student_id ?? null,
        role: roles?.[position] ?? null,
      })),
    })
  })

  for (const [studentId, modemId] of Object.entries(wiring.assignments)) {
    if (!linkOf(wiring, modemId)) {
      const student = students.find((item) => item.id === Number(studentId))
      issues.push({
        level: "error",
        text: `${title(modemId)} (${student?.full_name ?? "студент"}) не в паре — соедините модем с другим`,
      })
    }
  }

  for (const modem of modems) {
    if (modem.warning && linkOf(wiring, modem.id)) {
      issues.push({ level: "warning", text: `${modem.title}: ${modem.warning}` })
    }
  }

  if (!wiring.links.length) {
    issues.push({
      level: "error",
      text: "Соедините модемы в пары: потяните от точки справа у модема к другому модему",
    })
  }
  return { pairs, issues }
}

/**
 * Схема из прошлого запуска: только те модемы и студенты, что есть сейчас. Если в прошлый раз
 * были роли, первым в паре встаёт центр DAMA или станция № 1 Р-448ТН.
 */
export function fromLayout(
  layout: Schemas["LabModemLayoutOut"],
  modemIds: number[],
  studentIds: number[],
): Wiring {
  let wiring = EMPTY_WIRING
  for (const pair of layout.pairs) {
    const [a, b] = [...pair.modems].sort(
      (x, y) => Number(isFirst(y.role)) - Number(isFirst(x.role)),
    )
    if (!a || !b || !modemIds.includes(a.modem_id) || !modemIds.includes(b.modem_id)) continue
    wiring = link(wiring, a.modem_id, b.modem_id)
    for (const slot of pair.modems) {
      if (slot.student_id != null && studentIds.includes(slot.student_id)) {
        wiring = assign(wiring, slot.student_id, slot.modem_id)
      }
    }
  }
  return wiring
}

function isFirst(role: ModemRole | null | undefined): boolean {
  return !!role && FIRST_ROLES.has(role)
}
