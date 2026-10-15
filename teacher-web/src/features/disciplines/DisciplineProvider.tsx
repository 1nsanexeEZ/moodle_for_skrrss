import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react"

import { DisciplinePickerPage } from "./DisciplinePickerPage"
import { isDisciplineKey, type DisciplineKey } from "./disciplines"

type DisciplineContextValue = {
  discipline: DisciplineKey
  setDiscipline: (discipline: DisciplineKey) => void
}

const DisciplineContext = createContext<DisciplineContextValue | null>(null)

// Режим хранится отдельно для каждого преподавателя: разные преподаватели в одном браузере
// не должны видеть выбор друг друга.
function storageKey(teacherId: number) {
  return `heimdall-discipline:${teacherId}`
}

function readStoredDiscipline(teacherId: number): DisciplineKey | undefined {
  try {
    const value = localStorage.getItem(storageKey(teacherId))
    if (isDisciplineKey(value)) return value
  } catch {
    // localStorage может быть недоступен — спросим дисциплину снова
  }
  return undefined
}

/**
 * Глобальный режим кабинета: дисциплина, с которой преподаватель работает сейчас.
 * Пока режим не выбран, вместо страниц показывается выбор дисциплины.
 */
export function DisciplineProvider({
  teacherId,
  children,
}: {
  teacherId: number
  children: ReactNode
}) {
  const [discipline, setDisciplineState] = useState<DisciplineKey | undefined>(() =>
    readStoredDiscipline(teacherId),
  )

  const setDiscipline = useCallback(
    (next: DisciplineKey) => {
      setDisciplineState(next)
      try {
        localStorage.setItem(storageKey(teacherId), next)
      } catch {
        // режим не сохранится между сессиями — не страшно
      }
    },
    [teacherId],
  )

  const value = useMemo<DisciplineContextValue | null>(
    () => (discipline === undefined ? null : { discipline, setDiscipline }),
    [discipline, setDiscipline],
  )

  if (value === null) return <DisciplinePickerPage onSelect={setDiscipline} />

  return <DisciplineContext.Provider value={value}>{children}</DisciplineContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useDiscipline(): DisciplineContextValue {
  const context = useContext(DisciplineContext)
  if (!context) throw new Error("useDiscipline вызван вне DisciplineProvider")
  return context
}
