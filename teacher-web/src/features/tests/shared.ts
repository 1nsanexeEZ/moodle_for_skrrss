import type { AttemptBrief, QuestionOut } from "./api"

export type QuestionType = QuestionOut["type"]

export const QUESTION_TYPE_LABELS: Record<QuestionType, string> = {
  single: "Один ответ",
  multiple: "Несколько ответов",
  text: "Текстовый ответ",
  number: "Число",
}

export const TEST_STATUS_LABELS = {
  draft: "Черновик",
  published: "Опубликован",
  archived: "В архиве",
} as const

export const TEST_STATUS_STYLES = {
  draft: "bg-muted text-muted-foreground",
  published: "bg-success/12 text-success ring-1 ring-inset ring-success/25",
  archived: "bg-warning/12 text-warning ring-1 ring-inset ring-warning/25",
} as const

export const ATTEMPT_STATUS_LABELS = {
  in_progress: "Пишет",
  locked: "Нарушение",
  submitted: "Сдал",
  timed_out: "Время вышло",
  annulled: "Аннулирован",
} as const

/**
 * Раскладка дашборда: «пытался списать» — любой с хотя бы одним нарушением в попытке, даже если
 * преподаватель потом нажал «Продолжить». Остальные либо пишут, либо уже сдали честно.
 */
export function splitAttempts(attempts: AttemptBrief[]) {
  const caught = attempts
    .filter((a) => a.violations > 0)
    .sort(
      (a, b) =>
        (a.first_violation_at ?? "").localeCompare(b.first_violation_at ?? "") || a.id - b.id,
    )
  const clean = attempts.filter((a) => a.violations === 0)
  return {
    caught,
    writing: clean.filter((a) => a.status === "in_progress" || a.status === "locked"),
    finished: clean.filter((a) => a.status !== "in_progress" && a.status !== "locked"),
  }
}

/** Причины нарушений, которые присылает приложение студента. */
const VIOLATION_LABELS: Record<string, string> = {
  focus_lost: "Alt+Tab / ушёл из окна",
  minimized: "Свернул окно",
  fullscreen_exit: "Вышел из полноэкранного режима",
  blocked_keys: "Alt+Tab, Win или смена рабочего стола",
  close_attempt: "Пытался закрыть программу",
}

/** Тип нарушения → понятная преподавателю причина; незнакомый тип показываем как есть. */
export function violationLabel(type: string | null | undefined): string {
  if (!type) return "Нарушение"
  return VIOLATION_LABELS[type] ?? type
}

/** Секунды → «25 мин» или «1 ч 30 мин». */
export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `${minutes} мин`
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  return rest ? `${hours} ч ${rest} мин` : `${hours} ч`
}

/** Оставшееся время до дедлайна в формате MM:SS (не меньше нуля). */
export function remaining(deadlineIso: string, now = Date.now()): string {
  const diff = Math.max(0, Math.floor((new Date(deadlineIso).getTime() - now) / 1000))
  const m = Math.floor(diff / 60)
  const s = diff % 60
  return `${m}:${String(s).padStart(2, "0")}`
}
