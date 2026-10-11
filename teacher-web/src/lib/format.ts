/** plural(5, ["студент", "студента", "студентов"]) → "студентов" */
export function plural(n: number, forms: readonly [string, string, string]): string {
  const mod10 = n % 10
  const mod100 = n % 100
  if (mod10 === 1 && mod100 !== 11) return forms[0]
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return forms[1]
  return forms[2]
}

export function pluralize(n: number, forms: readonly [string, string, string]): string {
  return `${n} ${plural(n, forms)}`
}

const dateFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  year: "numeric",
})
const dateTimeFormat = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
})

export const formatDate = (iso: string) => dateFormat.format(new Date(iso))
export const formatDateTime = (iso: string) => dateTimeFormat.format(new Date(iso))

export function greeting(date = new Date()): string {
  const hour = date.getHours()
  if (hour < 5) return "Доброй ночи"
  if (hour < 12) return "Доброе утро"
  if (hour < 18) return "Добрый день"
  return "Добрый вечер"
}

/** «Иванов Иван Иванович» → «Иван Иванович» (как обращаются к преподавателю). */
export function polite(fullName: string): string {
  const parts = fullName.trim().split(/\s+/)
  return parts.length >= 3 ? parts.slice(1).join(" ") : fullName
}

export function initials(fullName: string): string {
  const parts = fullName.trim().split(/\s+/).filter(Boolean)
  return (parts[0]?.[0] ?? "") + (parts[1]?.[0] ?? "")
}

/** Стабильный оттенок (0–360) по строке — для цветных аватаров. */
export function hueFromString(value: string): number {
  let hash = 0
  for (const char of value) hash = (hash * 31 + char.charCodeAt(0)) | 0
  return Math.abs(hash) % 360
}

export function formatAverage(value: number | null | undefined): string {
  return value == null ? "—" : value.toFixed(1).replace(".", ",")
}
