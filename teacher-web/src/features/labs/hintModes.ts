import type { Schemas } from "@/lib/api/client"

export type HintMode = NonNullable<Schemas["LabLaunchOut"]["hint_mode"]>

/** Режимы подсказок на запуске РМ: что видит обучающийся в задании (сервер, services/hint_modes). */
export const HINT_MODES: { value: HintMode; label: string; description: string }[] = [
  {
    value: "training",
    label: "Обучение",
    description: "Все подсказки: значения и подробные шаги, куда нажать и что вписать.",
  },
  {
    value: "basic",
    label: "Базовые подсказки",
    description: "Значения и краткий порядок действий, без подробностей.",
  },
  {
    value: "control",
    label: "Контроль",
    description: "Только задание и значения. Процент и следующий этап обучающийся не видит.",
  },
]

export function hintModeLabel(mode: HintMode | undefined | null): string {
  return HINT_MODES.find((item) => item.value === mode)?.label ?? "Обучение"
}
