import type { Schemas } from "@/lib/api/client"

/**
 * Схема лабораторной с модемами: какой студент работает на каком модеме и какие модемы
 * соединены в пару «точка-точка» или в группу (РМ № 2, РМ № 3). На модеме не больше одного
 * студента, модем — не больше чем в одной паре или группе. На РМ № 2 студент ведёт сразу два модема,
 * на РМ № 3 — три станции: связь можно протянуть к каждому, а если модемы уже в группе — хватит и
 * одной (`seatMates`).
 */
export type Wiring = {
  /** studentId → его модемы: на РМ № 2 до двух, на РМ № 3 до трёх, на остальных один. */
  assignments: Record<number, number[]>
  /**
   * Пары и группы модемов в порядке создания. Место в списке — это роль: в DAMA первый — центр,
   * второй — станция; в Р-448ТН первый — станция № 1, второй — станция № 2; в группах роли идут
   * по порядку `modem_roles` из каталога.
   */
  links: number[][]
}

export type ModemRole = NonNullable<Schemas["LabModemSlotIn"]["role"]>

export type LabTopology = NonNullable<Schemas["LabCatalogEntryOut"]["topology"]>

export const ROLE_TITLES: Record<ModemRole, string> = {
  hub: "Центр",
  station: "Станция",
  station1: "Станция № 1",
  station2: "Станция № 2",
  rm2_hub: "DAMA Hub",
  rm2_inroute: "DAMA Inroute",
  rm2_station1: "DAMA Station № 1",
  rm2_station2: "DAMA Station № 2",
  rm3_hub: "HUB",
  rm3_station1: "Star Station № 1",
  rm3_station2: "Star Station № 2",
  rm3_station3: "Star Station № 3",
}

/**
 * Роли модемов по местам в паре или группе: первый модем получает первую роль. Приходят из каталога
 * (`modem_roles`), длина списка — размер группы. У scpc модемы равны — ролей нет.
 */
export type PairRoles = readonly ModemRole[]

/** Сколько модемов в паре или группе занятия. */
export function groupSize(roles?: PairRoles): number {
  return roles?.length ?? 2
}

/** Роли, с которыми модем встаёт в паре первым, если у занятия другие роли. */
const FIRST_ROLES = new Set<ModemRole>(["hub", "station1"])

export const EMPTY_WIRING: Wiring = { assignments: {}, links: [] }

/**
 * Места в группе, которые ведёт один студент. РМ № 2: центр и inroute, обе станции. РМ № 3: все три
 * станции, а центр — другой студент.
 */
const GROUP_SEATS: readonly (readonly ModemRole[])[] = [
  ["rm2_hub", "rm2_inroute"],
  ["rm2_station1", "rm2_station2"],
  ["rm3_station1", "rm3_station2", "rm3_station3"],
]

/** Модемы, которые ведёт тот же студент, что и `modemId`, включая его самого. */
export function seatMates(wiring: Wiring, modemId: number, roles?: PairRoles): number[] {
  const group = linkOf(wiring, modemId)
  const role = group && roles?.[group.indexOf(modemId)]
  const seat = role && GROUP_SEATS.find((places) => places.includes(role))
  if (!group || !roles || !seat) return [modemId]
  return group.filter((_, place) => seat.includes(roles[place]))
}

/** Студент за модемом: свой или, в группе, тот, кто ведёт другой модем этой стороны. */
export function seatedStudent(
  wiring: Wiring,
  modemId: number,
  roles?: PairRoles,
): number | undefined {
  for (const modem of seatMates(wiring, modemId, roles)) {
    const student = studentOf(wiring, modem)
    if (student !== undefined) return student
  }
  return undefined
}

export type ModemPairDraft = Schemas["LabModemPairIn"]

export function studentOf(wiring: Wiring, modemId: number): number | undefined {
  const entry = Object.entries(wiring.assignments).find(([, modems]) => modems.includes(modemId))
  return entry ? Number(entry[0]) : undefined
}

export function linkOf(wiring: Wiring, modemId: number): number[] | undefined {
  return wiring.links.find((group) => group.includes(modemId))
}

/** Все модемы, которые ведёт студент: соединённые с ним и подтянувшиеся по стороне группы. */
export function modemsOf(wiring: Wiring, studentId: number, roles?: PairRoles): number[] {
  const own = wiring.assignments[studentId] ?? []
  return [...new Set(own.flatMap((modem) => seatMates(wiring, modem, roles)))]
}

/**
 * Посадить студента за модем. Прежний студент этого модема (и его стороны в группе) встаёт. Обычно
 * студент пересаживается, а в группе ведёт несколько модемов, поэтому новый добавляется к прежним:
 * если модемы ещё не в группе, остаются последние из прежних, если в группе — те, что с этой стороны.
 */
export function assign(
  wiring: Wiring,
  studentId: number,
  modemId: number,
  roles?: PairRoles,
): Wiring {
  const mates = seatMates(wiring, modemId, roles)
  const assignments: Record<number, number[]> = {}
  for (const [student, modems] of Object.entries(wiring.assignments)) {
    const left = modems.filter((modem) => !mates.includes(modem))
    if (Number(student) !== studentId && left.length) assignments[Number(student)] = left
  }
  const current = wiring.assignments[studentId] ?? []
  const widest = Math.max(
    0,
    ...GROUP_SEATS.filter((seat) => roles?.some((role) => seat.includes(role))).map(
      (seat) => seat.length,
    ),
  )
  const kept = widest
    ? current
        .filter((modem) => modem !== modemId)
        .filter((modem) => mates.includes(modem) || !linkOf(wiring, modem))
        .slice(-(widest - 1))
    : []
  assignments[studentId] = [...kept, modemId]
  return { ...wiring, assignments }
}

/** Снять студента с модема; в группе — со всей его стороны. Без модема — со всех. */
export function unassign(
  wiring: Wiring,
  studentId: number,
  modemId?: number,
  roles?: PairRoles,
): Wiring {
  const assignments = { ...wiring.assignments }
  const mates = modemId === undefined ? undefined : seatMates(wiring, modemId, roles)
  const left = mates ? (assignments[studentId] ?? []).filter((m) => !mates.includes(m)) : []
  if (left.length) assignments[studentId] = left
  else delete assignments[studentId]
  return { ...wiring, assignments }
}

/** Убрать из схемы пары и группы, где есть эти модемы, и добавить новую из них. */
function addGroup(wiring: Wiring, modems: number[]): Wiring {
  const links = wiring.links.filter((group) => !group.some((modem) => modems.includes(modem)))
  return { ...wiring, links: [...links, modems] }
}

/**
 * Соединить два модема. В паре (size = 2) их прежние пары распадаются. В группе модем встаёт на
 * свободное место в группе второго, а если мест нет, они начинают новую группу.
 */
export function link(wiring: Wiring, a: number, b: number, size = 2): Wiring {
  if (a === b) return wiring
  if (size === 2) return addGroup(wiring, [a, b])
  const together = wiring.links.find((group) => group.includes(a) && group.includes(b))
  if (together) return wiring
  const target = wiring.links.find(
    (group) => group.length < size && (group.includes(a) || group.includes(b)),
  )
  if (!target) return addGroup(wiring, [a, b])
  const joining = target.includes(a) ? b : a
  return {
    ...wiring,
    links: wiring.links
      .map((group) =>
        group === target ? [...group, joining] : group.filter((modem) => modem !== joining),
      )
      .filter((group) => group.length >= 2),
  }
}

/** Роль модема по его месту в паре или группе. */
export function roleOf(wiring: Wiring, modemId: number, roles: PairRoles): ModemRole | undefined {
  const group = linkOf(wiring, modemId)
  return group ? roles[group.indexOf(modemId)] : undefined
}

/** Поменять роли в паре местами: центр и станцию DAMA, станции № 1 и № 2 Р-448ТН. */
export function swapRoles(wiring: Wiring, modemId: number): Wiring {
  return {
    ...wiring,
    links: wiring.links.map((group) => (group.includes(modemId) ? [...group].reverse() : group)),
  }
}

/**
 * Поставить модем на другое место в его группе: прежний модем этого места встаёт на его место.
 * Студенты остаются на своих ролях и пересаживаются вместе с местом. Иначе студент станций, чей модем
 * стал центром, вёл бы модемы обеих сторон и группу нельзя было бы запустить.
 */
export function moveToPlace(wiring: Wiring, modemId: number, place: number): Wiring {
  const group = linkOf(wiring, modemId)
  const from = group?.indexOf(modemId) ?? -1
  if (!group || from < 0 || place < 0 || place >= group.length || place === from) return wiring
  const other = group[place]
  const swap = (modem: number) => (modem === modemId ? other : modem === other ? modemId : modem)
  return {
    links: wiring.links.map((item) => (item === group ? item.map(swap) : item)),
    assignments: Object.fromEntries(
      Object.entries(wiring.assignments).map(([student, modems]) => [student, modems.map(swap)]),
    ),
  }
}

/** Разорвать связь: второй модем выходит из группы, от пары не остаётся ничего. */
export function unlink(wiring: Wiring, a: number, b: number): Wiring {
  return {
    ...wiring,
    links: wiring.links
      .map((group) =>
        group.includes(a) && group.includes(b) ? group.filter((modem) => modem !== b) : group,
      )
      .filter((group) => group.length >= 2),
  }
}

/** Модемы по порядку: попарно 1↔2, 3↔4, … или группами по `size` (среди свободных модемов). */
export function linkInOrder(wiring: Wiring, modemIds: number[], size = 2): Wiring {
  const free = modemIds.filter((id) => !linkOf(wiring, id))
  let next = wiring
  for (let index = 0; index + size <= free.length; index += size) {
    next = addGroup(next, free.slice(index, index + size))
  }
  return next
}

/**
 * Готовые пары или группы (с сервера, по рабочим местам аудитории). Берутся только те, где все
 * модемы есть на схеме и ещё свободны.
 */
export function linkGroups(wiring: Wiring, groups: number[][], modemIds: number[]): Wiring {
  let next = wiring
  for (const group of groups) {
    if (group.every((id) => modemIds.includes(id) && !linkOf(next, id))) {
      next = addGroup(next, group)
    }
  }
  return next
}

/** Свободных студентов по алфавиту — за свободные модемы в парах, по порядку пар. */
export function seatInOrder(wiring: Wiring, studentIds: number[], roles?: PairRoles): Wiring {
  const freeStudents = studentIds.filter((id) => wiring.assignments[id] === undefined)
  // В группе студент получает сразу всю сторону, поэтому от стороны считается только первый.
  const freeModems = wiring.links
    .flat()
    .filter((modem) => seatedStudent(wiring, modem, roles) === undefined)
    .filter((modem) => seatMates(wiring, modem, roles)[0] === modem)
  let next = wiring
  freeModems.forEach((modem, index) => {
    if (index < freeStudents.length) next = assign(next, freeStudents[index], modem, roles)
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
 * `roles` — роли пары или группы: каждому модему передаётся роль по его месту, а длина списка —
 * размер группы. Неполная группа в запуск не идёт.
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
  const size = groupSize(roles)
  const word = size > 2 ? "Группа" : "Пара"
  const member = size > 2 ? "в группе" : "в паре"

  wiring.links.forEach((group, index) => {
    const names = group.map(title).join(" ↔ ")
    if (group.length !== size) {
      issues.push({
        level: "error",
        text: `${word} ${index + 1} (${names}): нужно модемов — ${size}, соединено ${group.length}`,
      })
      return
    }
    const slots = group.map((modem) => ({
      modem_id: modem,
      student_id: seatedStudent(wiring, modem, roles),
    }))
    const seatConflict = group.some((modem) => {
      const seated = seatMates(wiring, modem, roles).map((mate) => studentOf(wiring, mate))
      return new Set(seated.filter((student) => student !== undefined)).size > 1
    })
    if (seatConflict) {
      const rule = roles?.includes("rm3_hub")
        ? "все три станции ведёт один студент"
        : "центр с inroute и обе станции ведёт один студент"
      issues.push({ level: "error", text: `${word} ${index + 1} (${names}): ${rule}` })
      return
    }
    const starIssue = roles?.includes("rm3_hub") ? starSeatingIssue(slots, roles) : undefined
    if (starIssue) {
      issues.push({ level: "error", text: `${word} ${index + 1} (${names}): ${starIssue}` })
      return
    }
    if (slots.every((slot) => slot.student_id === undefined)) {
      issues.push({
        level: "error",
        text: `${word} ${index + 1} (${names}): посадите за модемы хотя бы одного студента`,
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

  for (const [studentId, seated] of Object.entries(wiring.assignments)) {
    for (const modemId of seated) {
      if (!linkOf(wiring, modemId)) {
        const student = students.find((item) => item.id === Number(studentId))
        issues.push({
          level: "error",
          text: `${title(modemId)} (${student?.full_name ?? "студент"}) не ${member} — соедините модем с другим`,
        })
      }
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
      text: `Соедините модемы ${size > 2 ? "в группы" : "в пары"}: потяните от точки справа у модема к другому модему`,
    })
  }
  return { pairs, issues }
}

/** РМ № 3: центр ведёт один студент, все три станции — другой. */
function starSeatingIssue(
  slots: { student_id: number | undefined }[],
  roles: PairRoles,
): string | undefined {
  const hub = slots[roles.indexOf("rm3_hub")]?.student_id
  const stations = slots.filter((_, place) => roles[place] !== "rm3_hub")
  if (hub === undefined || stations.some((slot) => slot.student_id === undefined)) {
    return "посадите одного студента за центр и другого за станции"
  }
  return stations.some((slot) => slot.student_id === hub)
    ? "центр и станции ведут разные студенты"
    : undefined
}

/**
 * Схема из прошлого запуска: только те модемы и студенты, что есть сейчас. Модемы встают на места
 * своих ролей. Если роли в прошлый раз были от другого занятия, первым в паре встаёт центр DAMA
 * или станция № 1 Р-448ТН.
 */
export function fromLayout(
  layout: Schemas["LabModemLayoutOut"],
  modemIds: number[],
  studentIds: number[],
  roles?: PairRoles,
): Wiring {
  const rank = (role: ModemRole | null | undefined) =>
    role && roles?.includes(role) ? roles.indexOf(role) : isFirst(role) ? 0 : 1
  let wiring = EMPTY_WIRING
  for (const pair of layout.pairs) {
    const ordered = [...pair.modems].sort((x, y) => rank(x.role) - rank(y.role))
    if (ordered.length < 2 || !ordered.every((slot) => modemIds.includes(slot.modem_id))) continue
    wiring = addGroup(
      wiring,
      ordered.map((slot) => slot.modem_id),
    )
    for (const slot of pair.modems) {
      if (slot.student_id != null && studentIds.includes(slot.student_id)) {
        wiring = assign(wiring, slot.student_id, slot.modem_id, roles)
      }
    }
  }
  return wiring
}

function isFirst(role: ModemRole | null | undefined): boolean {
  return !!role && FIRST_ROLES.has(role)
}
