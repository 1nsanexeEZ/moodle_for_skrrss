import { Button } from "@/components/ui/button"

import { DISCIPLINES, type DisciplineKey } from "./disciplines"
import { useDiscipline } from "./DisciplineProvider"

/**
 * Предупреждение на экране запуска, если он относится к другой дисциплине, чем выбранный режим.
 * Экран открыт по ссылке, поэтому режим не переключается сам: преподаватель решает сам.
 */
export function DisciplineMismatchNotice({ discipline }: { discipline: DisciplineKey }) {
  const { discipline: current, setDiscipline } = useDiscipline()
  if (current === discipline) return null
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warning/40 bg-warning/10 px-4 py-3 text-sm">
      <span>
        Этот запуск относится к {DISCIPLINES[discipline].title}, а сейчас выбран режим{" "}
        {DISCIPLINES[current].title}.
      </span>
      <Button variant="outline" size="sm" onClick={() => setDiscipline(discipline)}>
        Переключить на {DISCIPLINES[discipline].title}
      </Button>
    </div>
  )
}
