import type { Schemas } from "@/lib/api/client"

import { isFieldValid } from "./assignment"

/**
 * Задание группы РМ № 3: частоты прямого канала и каналов TDMA, адреса, SVLAN и ПК модемов. Выбор
 * плана подставляет его значения, дальше преподаватель правит их руками, поэтому в форме они
 * лежат строками — как их набирают. Сети TX map и SVLAN RX сервер выводит из этих значений сам.
 */
export type Rm3Assignment = Schemas["Rm3Assignment"]
export type Rm3Carrier = "forward" | "tdma1" | "tdma2"
export type Rm3Node = "hub" | "station1" | "station2" | "station3"
export type Rm3CarrierField = keyof Schemas["Rm3Carrier"]
export type Rm3NodeField = keyof Schemas["Rm3Node"]
export type Rm3Form = Record<Rm3Carrier, Record<Rm3CarrierField, string>> &
  Record<Rm3Node, Record<Rm3NodeField, string>>

export const RM3_CARRIERS: readonly Rm3Carrier[] = ["forward", "tdma1", "tdma2"]
// Показываем в порядке физических модемов; ключ stationN в задании означает УТК № N.
export const RM3_NODES: readonly Rm3Node[] = ["hub", "station3", "station2", "station1"]
export const RM3_CARRIER_FIELDS: readonly Rm3CarrierField[] = ["rx_khz", "tx_khz"]
export const RM3_NODE_FIELDS: readonly Rm3NodeField[] = ["ip_address", "svlan", "pc_address"]

export const RM3_CARRIER_TITLES: Record<Rm3Carrier, string> = {
  forward: "Прямой канал",
  tdma1: "Канал TDMA 1",
  tdma2: "Канал TDMA 2",
}

export const RM3_NODE_TITLES: Record<Rm3Node, string> = {
  hub: "HUB",
  station3: "Модем № 1 (УТК № 3)",
  station2: "Модем № 2 (УТК № 2)",
  station1: "Модем № 3 (УТК № 1)",
}

export const RM3_FIELD_TITLES: Record<Rm3CarrierField | Rm3NodeField, string> = {
  rx_khz: "RX, кГц",
  tx_khz: "TX, кГц",
  ip_address: "IP модема",
  svlan: "SVLAN",
  pc_address: "IP ПК",
}

// Гетеродины Ku-трактов (rm3_progress.RX_LO_KHZ, TX_LO_KHZ): на ПЧ несущая — RF − LO.
const RX_LO_KHZ = 10_000_000
const TX_LO_KHZ = 12_800_000
const IF_MIN_KHZ = 950_000
const IF_MAX_KHZ = 2_150_000
// Половина полосы несущей, SymRate × 1,2 / 2: прямой канал 8300 кСимв/с, канал TDMA 690 кСимв/с.
const HALF_BAND_KHZ: Record<Rm3Carrier, number> = { forward: 4_980, tdma1: 414, tdma2: 414 }
// Carrier search bw: ближе к чужой несущей демодулятор может её захватить.
const SEARCH_BW_KHZ = 1_800

export function toRm3Form(assignment: Rm3Assignment): Rm3Form {
  const carrier = (values: Schemas["Rm3Carrier"]) => ({
    rx_khz: String(values.rx_khz),
    tx_khz: String(values.tx_khz),
  })
  const node = (values: Schemas["Rm3Node"]) => ({
    ip_address: values.ip_address,
    svlan: String(values.svlan),
    pc_address: values.pc_address,
  })
  return {
    forward: carrier(assignment.forward),
    tdma1: carrier(assignment.tdma1),
    tdma2: carrier(assignment.tdma2),
    hub: node(assignment.hub),
    station1: node(assignment.station1),
    station2: node(assignment.station2),
    station3: node(assignment.station3),
  }
}

export function toRm3Assignment(form: Rm3Form): Rm3Assignment {
  const carrier = (part: Rm3Carrier) => ({
    rx_khz: Number(form[part].rx_khz.trim()),
    tx_khz: Number(form[part].tx_khz.trim()),
  })
  const node = (part: Rm3Node) => ({
    ip_address: form[part].ip_address.trim(),
    svlan: Number(form[part].svlan.trim()),
    pc_address: form[part].pc_address.trim(),
  })
  return {
    forward: carrier("forward"),
    tdma1: carrier("tdma1"),
    tdma2: carrier("tdma2"),
    hub: node("hub"),
    station1: node("station1"),
    station2: node("station2"),
    station3: node("station3"),
  }
}

export function isRm3FieldValid(field: Rm3CarrierField | Rm3NodeField, value: string): boolean {
  return isFieldValid(field, value)
}

function subnet(address: string): string {
  return address.trim().split(".").slice(0, 3).join(".")
}

/** Новое значение поля. ПК идёт за адресом модема: его шлюз — модем, сеть у них одна. */
export function setRm3Field(
  form: Rm3Form,
  part: Rm3Carrier | Rm3Node,
  field: Rm3CarrierField | Rm3NodeField,
  value: string,
): Rm3Form {
  const next = { ...form, [part]: { ...form[part], [field]: value } } as Rm3Form
  if (field === "ip_address" && part !== "forward" && part !== "tdma1" && part !== "tdma2") {
    if (isFieldValid(field, value)) {
      const host = form[part].pc_address.trim().split(".").at(-1)
      next[part] = { ...next[part], pc_address: `${subnet(value)}.${host}` }
    }
  }
  return next
}

export type Rm3Issue = { level: "error" | "warning"; text: string }

const khz = (form: Rm3Form, part: Rm3Carrier, field: Rm3CarrierField) =>
  Number(form[part][field].trim())

/** Ошибки ввода одной группы: с ними занятие не начать, сервер такое задание тоже не примет. */
function groupErrors(group: number, form: Rm3Form): string[] {
  const wrong = [
    ...RM3_CARRIERS.flatMap((part) =>
      RM3_CARRIER_FIELDS.filter((field) => !isRm3FieldValid(field, form[part][field])).map(
        (field) => `${RM3_CARRIER_TITLES[part]}: ${RM3_FIELD_TITLES[field]}`,
      ),
    ),
    ...RM3_NODES.flatMap((part) =>
      RM3_NODE_FIELDS.filter((field) => !isRm3FieldValid(field, form[part][field])).map(
        (field) => `${RM3_NODE_TITLES[part]}: ${RM3_FIELD_TITLES[field]}`,
      ),
    ),
  ]
  if (wrong.length) return [`Группа ${group}: проверьте ${wrong.join(", ")}`]
  const errors: string[] = []
  for (const part of RM3_CARRIERS) {
    const rx = khz(form, part, "rx_khz") - RX_LO_KHZ
    const tx = khz(form, part, "tx_khz") - TX_LO_KHZ
    if ([rx, tx].some((value) => value < IF_MIN_KHZ || value > IF_MAX_KHZ)) {
      errors.push(
        `Группа ${group}, ${RM3_CARRIER_TITLES[part]}: вне диапазона модема — RX от 10 950 000 до 12 150 000, TX от 13 750 000 до 14 950 000 кГц`,
      )
    }
  }
  if (
    khz(form, "tdma1", "rx_khz") === khz(form, "tdma2", "rx_khz") &&
    khz(form, "tdma1", "tx_khz") === khz(form, "tdma2", "tx_khz")
  ) {
    errors.push(`Группа ${group}: у каналов TDMA 1 и 2 одни частоты, нужны разные`)
  }
  for (const part of RM3_NODES) {
    const { ip_address: ip, pc_address: pc } = form[part]
    if (subnet(pc) !== subnet(ip)) {
      errors.push(`Группа ${group}, ${RM3_NODE_TITLES[part]}: ПК не в сети модема`)
    } else if (pc.trim() === ip.trim()) {
      errors.push(`Группа ${group}, ${RM3_NODE_TITLES[part]}: у ПК и модема один адрес`)
    }
  }
  const networks = RM3_NODES.map((part) => subnet(form[part].ip_address))
  if (new Set(networks).size !== networks.length) {
    errors.push(`Группа ${group}: у центра и станций должны быть разные сети`)
  }
  const svlans = RM3_NODES.map((part) => Number(form[part].svlan.trim()))
  if (new Set(svlans).size !== svlans.length) {
    errors.push(`Группа ${group}: у центра и станций должны быть разные SVLAN`)
  }
  return errors
}

/** Полосы несущих группы на ПЧ со стороны передачи, кГц. */
function ifBands(form: Rm3Form): [number, number][] {
  return RM3_CARRIERS.map((part) => {
    const center = khz(form, part, "tx_khz") - TX_LO_KHZ
    return [center - HALF_BAND_KHZ[part], center + HALF_BAND_KHZ[part]]
  })
}

/**
 * Что сказать про задания всех групп. Передача и приём одной несущей сходятся на ПЧ, только если
 * TX − RX = TX LO − RX LO; иначе станции не услышат центр или центр — станции.
 */
export function rm3Issues(groups: { group: number; form: Rm3Form }[]): Rm3Issue[] {
  const issues: Rm3Issue[] = []
  const valid: { group: number; form: Rm3Form }[] = []
  for (const { group, form } of groups) {
    const errors = groupErrors(group, form)
    issues.push(...errors.map((text) => ({ level: "error" as const, text })))
    if (errors.length) continue
    valid.push({ group, form })
    for (const part of RM3_CARRIERS) {
      if (khz(form, part, "tx_khz") - khz(form, part, "rx_khz") !== TX_LO_KHZ - RX_LO_KHZ) {
        issues.push({
          level: "warning",
          text: `Группа ${group}, ${RM3_CARRIER_TITLES[part]}: TX и RX — разные несущие (TX должен быть на 2 800 000 кГц выше RX), связи по заданию не будет`,
        })
      }
    }
  }
  valid.forEach((first, index) => {
    for (const second of valid.slice(index + 1)) {
      const close = ifBands(first.form).some(([low, high]) =>
        ifBands(second.form).some(
          ([otherLow, otherHigh]) =>
            Math.max(low, otherLow) - Math.min(high, otherHigh) < SEARCH_BW_KHZ,
        ),
      )
      if (close) {
        issues.push({
          level: "warning",
          text: `Группы ${first.group} и ${second.group}: несущие пересекаются или ближе полосы поиска — на общей шине ПЧ будут мешать друг другу`,
        })
      }
      const theirs = new Set(RM3_NODES.map((part) => subnet(second.form[part].ip_address)))
      if (RM3_NODES.some((part) => theirs.has(subnet(first.form[part].ip_address)))) {
        issues.push({
          level: "warning",
          text: `Группы ${first.group} и ${second.group}: одна сеть — на общем коммутаторе адреса будут конфликтовать`,
        })
      }
    }
  })
  return issues
}
