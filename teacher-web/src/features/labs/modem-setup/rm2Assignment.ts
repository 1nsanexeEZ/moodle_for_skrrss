import type { Schemas } from "@/lib/api/client"

import { isFieldValid, type StationField } from "./assignment"

/**
 * Задание группы РМ № 2: частоты, адреса и SVLAN модемов. Выбор плана подставляет значения из пула,
 * дальше преподаватель правит их руками, поэтому в форме они лежат строками — как их набирают.
 * Сети TX map и SVLAN RX сервер выводит из этих значений сам.
 */
export type Rm2Assignment = Schemas["Rm2Assignment"]
export type Rm2Role = keyof Rm2Assignment
export type Rm2Field = Exclude<StationField, "pc_address">
export type Rm2Form = Record<Rm2Role, Partial<Record<Rm2Field, string>>>

export const RM2_ROLES: readonly Rm2Role[] = ["hub", "inroute", "station1", "station2"]

export const RM2_ROLE_TITLES: Record<Rm2Role, string> = {
  hub: "DAMA Hub",
  inroute: "DAMA Inroute",
  station1: "DAMA Station № 1",
  station2: "DAMA Station № 2",
}

export const RM2_FIELD_TITLES: Record<Rm2Field, string> = {
  tx_khz: "TX, кГц",
  rx_khz: "RX, кГц",
  ip_address: "IP модема",
  svlan: "SVLAN",
}

// Inroute только принимает: передачи и своего SVLAN у него нет.
const TRANSMITTER_FIELDS: readonly Rm2Field[] = ["tx_khz", "rx_khz", "ip_address", "svlan"]
export const RM2_ROLE_FIELDS: Record<Rm2Role, readonly Rm2Field[]> = {
  hub: TRANSMITTER_FIELDS,
  inroute: ["rx_khz", "ip_address"],
  station1: TRANSMITTER_FIELDS,
  station2: TRANSMITTER_FIELDS,
}

// Полоса обратного канала при 690 кСимв/с и rolloff 20 %: ближе несущие мешают друг другу.
const CARRIER_BAND_KHZ = 830

export function toRm2Form(assignment: Rm2Assignment): Rm2Form {
  const form = {} as Rm2Form
  for (const role of RM2_ROLES) {
    const values = assignment[role] as Partial<Record<Rm2Field, string | number>>
    form[role] = Object.fromEntries(
      RM2_ROLE_FIELDS[role].map((field) => [field, String(values[field])]),
    )
  }
  return form
}

function text(form: Rm2Form, role: Rm2Role, field: Rm2Field): string {
  return (form[role][field] ?? "").trim()
}

export function toRm2Assignment(form: Rm2Form): Rm2Assignment {
  const transmitter = (role: Rm2Role) => ({
    tx_khz: Number(text(form, role, "tx_khz")),
    rx_khz: Number(text(form, role, "rx_khz")),
    ip_address: text(form, role, "ip_address"),
    svlan: Number(text(form, role, "svlan")),
  })
  return {
    hub: transmitter("hub"),
    inroute: {
      rx_khz: Number(text(form, "inroute", "rx_khz")),
      ip_address: text(form, "inroute", "ip_address"),
    },
    station1: transmitter("station1"),
    station2: transmitter("station2"),
  }
}

export function isRm2FieldValid(field: Rm2Field, value: string | undefined): boolean {
  return isFieldValid(field, value ?? "")
}

function subnet(address: string): string {
  return address.split(".").slice(0, 3).join(".")
}

/** Новое значение поля. Inroute идёт за адресом центра: они обязаны быть в одной сети. */
export function setRm2Field(form: Rm2Form, role: Rm2Role, field: Rm2Field, value: string): Rm2Form {
  const next = { ...form, [role]: { ...form[role], [field]: value } }
  if (role === "hub" && field === "ip_address" && isFieldValid(field, value)) {
    const host = text(form, "inroute", "ip_address").split(".").at(-1)
    next.inroute = { ...form.inroute, ip_address: `${subnet(value.trim())}.${host}` }
  }
  return next
}

export type Rm2Issue = { level: "error" | "warning"; text: string }

/** Ошибки ввода одной группы: с ними занятие не начать, сервер такое задание тоже не примет. */
function groupErrors(group: number, form: Rm2Form): string[] {
  const wrong = RM2_ROLES.flatMap((role) =>
    RM2_ROLE_FIELDS[role]
      .filter((field) => !isRm2FieldValid(field, form[role][field]))
      .map((field) => `${RM2_ROLE_TITLES[role]}: ${RM2_FIELD_TITLES[field]}`),
  )
  if (wrong.length) return [`Группа ${group}: проверьте ${wrong.join(", ")}`]
  const errors: string[] = []
  const hub = text(form, "hub", "ip_address")
  const inroute = text(form, "inroute", "ip_address")
  if (subnet(hub) !== subnet(inroute)) {
    errors.push(`Группа ${group}: центр и inroute должны быть в одной сети`)
  } else if (hub === inroute) {
    errors.push(`Группа ${group}: у центра и inroute один адрес`)
  }
  const transmitters: Rm2Role[] = ["hub", "station1", "station2"]
  const networks = transmitters.map((role) => subnet(text(form, role, "ip_address")))
  if (new Set(networks).size !== networks.length) {
    errors.push(`Группа ${group}: у центра и станций должны быть разные сети`)
  }
  const svlans = transmitters.map((role) => text(form, role, "svlan"))
  if (new Set(svlans).size !== svlans.length) {
    errors.push(`Группа ${group}: у центра и станций должны быть разные SVLAN`)
  }
  return errors
}

/**
 * Что сказать про задания всех групп. `carrierSum` — сумма TX и RX одной несущей: при заданных LO она
 * постоянна, поэтому иначе приёмник не попадёт на несущую.
 */
export function rm2Issues(
  groups: { group: number; form: Rm2Form }[],
  carrierSum: number,
): Rm2Issue[] {
  const issues: Rm2Issue[] = []
  const khz = (form: Rm2Form, role: Rm2Role, field: Rm2Field) => Number(text(form, role, field))
  for (const { group, form } of groups) {
    const errors = groupErrors(group, form)
    issues.push(...errors.map((message) => ({ level: "error" as const, text: message })))
    if (errors.length) continue
    const carriers: [string, number, number][] = [
      ["TX центра и RX станции № 1", khz(form, "hub", "tx_khz"), khz(form, "station1", "rx_khz")],
      ["TX центра и RX станции № 2", khz(form, "hub", "tx_khz"), khz(form, "station2", "rx_khz")],
      ["TX станции № 1 и RX центра", khz(form, "station1", "tx_khz"), khz(form, "hub", "rx_khz")],
      [
        "TX станции № 2 и RX inroute",
        khz(form, "station2", "tx_khz"),
        khz(form, "inroute", "rx_khz"),
      ],
    ]
    for (const [title, tx, rx] of carriers) {
      if (tx + rx !== carrierSum) {
        issues.push({
          level: "warning",
          text: `Группа ${group}: ${title} — разные несущие, связи по заданию не будет`,
        })
      }
    }
  }
  const transmitters: Rm2Role[] = ["hub", "station1", "station2"]
  groups.forEach((first, index) => {
    for (const second of groups.slice(index + 1)) {
      const close = transmitters.some((a) =>
        transmitters.some(
          (b) =>
            Math.abs(khz(first.form, a, "tx_khz") - khz(second.form, b, "tx_khz")) <
            CARRIER_BAND_KHZ,
        ),
      )
      if (close) {
        issues.push({
          level: "warning",
          text: `Группы ${first.group} и ${second.group}: несущие пересекаются — если они на общем сумматоре, будут мешать друг другу`,
        })
      }
      const same = transmitters.some((a) =>
        transmitters.some(
          (b) =>
            subnet(text(first.form, a, "ip_address")) ===
            subnet(text(second.form, b, "ip_address")),
        ),
      )
      if (same) {
        issues.push({
          level: "warning",
          text: `Группы ${first.group} и ${second.group}: одна сеть — на общем коммутаторе адреса будут конфликтовать`,
        })
      }
    }
  })
  return issues
}
