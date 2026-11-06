import type { Schemas } from "@/lib/api/client"

/**
 * Задание пары РМ № 1: частоты и адреса станций. Выбор плана подставляет значения из пула, дальше
 * преподаватель правит их руками, поэтому в форме они лежат строками — как их набирают.
 */
export type PairAssignment = Schemas["PairAssignment"]
export type StationKey = "station1" | "station2"
export type StationField = keyof Schemas["StationAssignment"]
export type AssignmentForm = Record<StationKey, Record<StationField, string>>

export const STATION_KEYS: readonly StationKey[] = ["station1", "station2"]

export const STATION_TITLES: Record<StationKey, string> = {
  station1: "Ст. 1",
  station2: "Ст. 2",
}

export const FIELD_TITLES: Record<StationField, string> = {
  tx_khz: "TX, кГц",
  rx_khz: "RX, кГц",
  ip_address: "IP модема",
  svlan: "SVLAN",
  pc_address: "IP ПК",
}

export const FIELD_ORDER: readonly StationField[] = [
  "tx_khz",
  "rx_khz",
  "ip_address",
  "svlan",
  "pc_address",
]

// Полоса несущей при 690 кСимв/с и rolloff 20 %: ближе несущие на общем сумматоре мешают друг другу.
const CARRIER_BAND_KHZ = 830

export function toForm(assignment: PairAssignment): AssignmentForm {
  const station = (values: Schemas["StationAssignment"]) => ({
    tx_khz: String(values.tx_khz),
    rx_khz: String(values.rx_khz),
    ip_address: values.ip_address,
    svlan: String(values.svlan),
    pc_address: values.pc_address,
  })
  return { station1: station(assignment.station1), station2: station(assignment.station2) }
}

export function toAssignment(form: AssignmentForm): PairAssignment {
  const station = (values: AssignmentForm[StationKey]) => ({
    tx_khz: Number(values.tx_khz),
    rx_khz: Number(values.rx_khz),
    ip_address: values.ip_address.trim(),
    svlan: Number(values.svlan),
    pc_address: values.pc_address.trim(),
  })
  return { station1: station(form.station1), station2: station(form.station2) }
}

function isHostAddress(value: string): boolean {
  const octets = value.trim().split(".")
  return (
    octets.length === 4 &&
    octets.every((octet) => /^\d{1,3}$/.test(octet) && Number(octet) <= 255) &&
    Number(octets[3]) >= 1 &&
    Number(octets[3]) <= 254
  )
}

function isIntegerBetween(value: string, min: number, max: number): boolean {
  return /^\d+$/.test(value.trim()) && Number(value) >= min && Number(value) <= max
}

export function isFieldValid(field: StationField, value: string): boolean {
  if (field === "svlan") return isIntegerBetween(value, 1, 4094)
  if (field === "ip_address" || field === "pc_address") return isHostAddress(value)
  return isIntegerBetween(value, 1, 99_999_999)
}

/** Сеть /24 адреса: первые три октета. */
function subnet(address: string): string {
  return address.trim().split(".").slice(0, 3).join(".")
}

/** Новое значение поля. ПК идёт за адресом модема: его шлюз — модем, сеть у них одна. */
export function setField(
  form: AssignmentForm,
  station: StationKey,
  field: StationField,
  value: string,
): AssignmentForm {
  const next = { ...form[station], [field]: value }
  if (field === "ip_address" && isHostAddress(value)) {
    const host = form[station].pc_address.trim().split(".").at(-1)
    next.pc_address = `${subnet(value)}.${host}`
  }
  return { ...form, [station]: next }
}

export type AssignmentIssue = { level: "error" | "warning"; text: string }

/** Ошибки ввода одной пары: с ними занятие не начать, сервер такое задание тоже не примет. */
function pairErrors(pair: number, form: AssignmentForm): string[] {
  const errors: string[] = []
  for (const station of STATION_KEYS) {
    const values = form[station]
    const wrong = FIELD_ORDER.filter((field) => !isFieldValid(field, values[field]))
    if (wrong.length) {
      const fields = wrong.map((field) => FIELD_TITLES[field]).join(", ")
      errors.push(`Пара ${pair}, ${STATION_TITLES[station]}: проверьте ${fields}`)
      continue
    }
    if (subnet(values.pc_address) !== subnet(values.ip_address)) {
      errors.push(`Пара ${pair}, ${STATION_TITLES[station]}: ПК не в сети модема`)
    } else if (values.pc_address.trim() === values.ip_address.trim()) {
      errors.push(`Пара ${pair}, ${STATION_TITLES[station]}: у ПК и модема один адрес`)
    }
  }
  const valid = STATION_KEYS.every((station) => isHostAddress(form[station].ip_address))
  if (valid && subnet(form.station1.ip_address) === subnet(form.station2.ip_address)) {
    errors.push(`Пара ${pair}: у станций одна сеть — нужны разные`)
  }
  return errors
}

/**
 * Что сказать про задания всех пар. `carrierSum` — сумма TX одной станции и RX другой: при заданных
 * LO она постоянна, поэтому иначе приём корреспондента не попадёт на несущую.
 */
export function assignmentIssues(
  pairs: { pair: number; form: AssignmentForm }[],
  carrierSum: number,
): AssignmentIssue[] {
  const issues: AssignmentIssue[] = []
  for (const { pair, form } of pairs) {
    const errors = pairErrors(pair, form)
    issues.push(...errors.map((text) => ({ level: "error" as const, text })))
    if (errors.length) continue
    const meets = (tx: StationKey, rx: StationKey) =>
      Number(form[tx].tx_khz) + Number(form[rx].rx_khz) === carrierSum
    if (!meets("station1", "station2")) {
      issues.push({
        level: "warning",
        text: `Пара ${pair}: TX ст. 1 и RX ст. 2 — разные несущие, связи по заданию не будет`,
      })
    }
    if (!meets("station2", "station1")) {
      issues.push({
        level: "warning",
        text: `Пара ${pair}: TX ст. 2 и RX ст. 1 — разные несущие, связи по заданию не будет`,
      })
    }
  }
  pairs.forEach((first, index) => {
    for (const second of pairs.slice(index + 1)) {
      const close = STATION_KEYS.some((a) =>
        STATION_KEYS.some(
          (b) =>
            Math.abs(Number(first.form[a].tx_khz) - Number(second.form[b].tx_khz)) <
            CARRIER_BAND_KHZ,
        ),
      )
      if (close) {
        issues.push({
          level: "warning",
          text: `Пары ${first.pair} и ${second.pair}: несущие пересекаются — если они на общем сумматоре, будут мешать друг другу`,
        })
      }
      const same = STATION_KEYS.some((a) =>
        STATION_KEYS.some(
          (b) => subnet(first.form[a].ip_address) === subnet(second.form[b].ip_address),
        ),
      )
      if (same) {
        issues.push({
          level: "warning",
          text: `Пары ${first.pair} и ${second.pair}: одна сеть — на общем коммутаторе адреса будут конфликтовать`,
        })
      }
    }
  })
  return issues
}
