import type { Modem } from "./api"

export const MODEM_STATES: Record<
  Modem["state"],
  { label: string; badgeClass: string; iconClass: string }
> = {
  online: {
    label: "На связи",
    badgeClass: "bg-success/12 text-success ring-1 ring-success/25 ring-inset",
    iconClass: "bg-success/12 text-success",
  },
  offline: {
    label: "Не отвечает",
    badgeClass: "bg-destructive/10 text-destructive ring-1 ring-destructive/25 ring-inset",
    iconClass: "bg-destructive/10 text-destructive",
  },
  wrong_device: {
    label: "Другой модем",
    badgeClass: "bg-warning/15 text-foreground ring-1 ring-warning/40 ring-inset",
    iconClass: "bg-warning/15 text-warning",
  },
  unknown: {
    label: "Проверяем…",
    badgeClass: "",
    iconClass: "bg-muted text-muted-foreground",
  },
}

const khzFormat = new Intl.NumberFormat("ru-RU", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
})

/** 1410000 кГц → «1 410,000 МГц». */
export function formatKhz(khz: number): string {
  return `${khzFormat.format(khz / 1000)} МГц`
}

export function formatDbm(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : `${value.toFixed(1)} dBm`
}

/** «только что», «12 с назад», «3 мин назад». */
export function formatAge(iso: string, now = Date.now()): string {
  const seconds = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000))
  if (seconds < 3) return "только что"
  if (seconds < 60) return `${seconds} с назад`
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `${minutes} мин назад`
  return `${Math.round(minutes / 60)} ч назад`
}
