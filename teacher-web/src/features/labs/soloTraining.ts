import type { Modem } from "@/features/modems/api"

import type { Lab, LabBoard, LabLaunchCreate } from "./api"
import type { ModemRole } from "./modem-setup/wiring"

const PLAN_FIELDS = {
  "r448tn-c-band": "frequency_plans",
  rm2: "rm2_plans",
  rm3: "rm3_plans",
} as const

type SoloLabKey = keyof typeof PLAN_FIELDS

export const SOLO_TRAINING_LABEL = "Индивидуальная тренировка"
export const SOLO_TX_WARNING =
  "Передача (TX) должна оставаться выключенной на протяжении всей тренировки."

export function supportsSoloTraining(lab: Lab): lab is Lab & { key: SoloLabKey } {
  return (
    lab.setup === "modems" &&
    lab.integration_status !== "planned" &&
    Object.prototype.hasOwnProperty.call(PLAN_FIELDS, lab.key)
  )
}

export function soloPlanNumbers(lab: Lab & { key: SoloLabKey }) {
  return lab[PLAN_FIELDS[lab.key]].map(({ number }) => number)
}

export function soloModemOptions(
  labKey: SoloLabKey,
  modems: Modem[],
  activeLaunches: LabBoard["launches"],
) {
  // Борда всех дисциплин отдаёт названия модемов, но не ID. При гонке или переименовании
  // окончательную проверку по ID делает сервер при запуске.
  const busy = new Set(
    activeLaunches.flatMap((launch) =>
      launch.pairs.flatMap((pair) => pair.modems.map((modem) => modem.title)),
    ),
  )
  return modems.filter(({ state, title, model }) => {
    if (state !== "online" || busy.has(title) || !model) return false
    if (/^(?:UHP|CEL)-20X\b/i.test(model)) return true
    return labKey === "r448tn-c-band" && /^UHP .*\bSW3\b/i.test(model)
  })
}

export function buildSoloLaunch({
  labKey,
  groupId,
  studentId,
  modemId,
  role,
  plan,
}: {
  labKey: SoloLabKey
  groupId: number
  studentId: number
  modemId: number
  role: ModemRole
  plan: number
}): LabLaunchCreate {
  return {
    solo: true,
    lab_key: labKey,
    group_id: groupId,
    pairs: [],
    modem_pairs: [
      { modems: [{ student_id: studentId, modem_id: modemId, role }], frequency_plan: plan },
    ],
    link: { medium: "bus", translation_khz: 0 },
    allow_without_admission: false,
    hint_mode: "training",
  }
}
