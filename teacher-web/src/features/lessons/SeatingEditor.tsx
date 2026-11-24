import { Eraser, Shuffle } from "lucide-react"

import { Button } from "@/components/ui/button"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import { evenSeating, type Seating } from "./api"

export type SeatingRm = { key: string; short: string }
type SeatingStudent = { id: number; full_name: string }

type SeatingEditorProps = {
  rms: SeatingRm[]
  students: SeatingStudent[]
  seating: Seating
  onChange: (seating: Seating) => void
}

function rmOf(seating: Seating, studentId: number): string | undefined {
  return Object.entries(seating).find(([, ids]) => ids.includes(studentId))?.[0]
}

/** Пересадить обучающегося: убрать со старого РМ и поставить в конец нового (или никуда). */
function moveStudent(seating: Seating, studentId: number, target: string | undefined): Seating {
  const next: Seating = {}
  for (const [key, ids] of Object.entries(seating)) next[key] = ids.filter((id) => id !== studentId)
  if (target) next[target] = [...(next[target] ?? []), studentId]
  return next
}

/**
 * Рассадка обучающихся по РМ: у каждого обучающегося ряд кнопок «—», «РМ № 1», «РМ № 2»… Кто не пришёл —
 * «—». Сверху — сколько обучающихся на каждом РМ.
 */
export function SeatingEditor({ rms, students, seating, onChange }: SeatingEditorProps) {
  const seatedCount = Object.values(seating).reduce((sum, ids) => sum + ids.length, 0)
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        {rms.map((rm) => {
          const count = seating[rm.key]?.length ?? 0
          return (
            <span
              key={rm.key}
              className={cn(
                "rounded-lg px-2.5 py-1 text-xs font-medium ring-1 ring-inset",
                count ? "bg-primary/10 text-primary ring-primary/20" : "text-muted-foreground",
              )}
            >
              {rm.short}: {pluralize(count, ["обучающийся", "обучающегося", "обучающихся"])}
            </span>
          )
        })}
        <span className="flex-1" />
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={!students.length}
          onClick={() =>
            onChange(
              evenSeating(
                rms.map((rm) => rm.key),
                students
                  .filter((student) => (seatedCount ? rmOf(seating, student.id) : true))
                  .map((student) => student.id),
              ),
            )
          }
        >
          <Shuffle />
          Рассадить поровну
        </Button>
        <Button type="button" variant="ghost" size="sm" onClick={() => onChange({})}>
          <Eraser />
          Никого
        </Button>
      </div>
      <ul className="divide-y rounded-xl border">
        {students.map((student) => {
          const current = rmOf(seating, student.id)
          return (
            <li
              key={student.id}
              className="flex flex-col gap-2 px-3 py-2 sm:flex-row sm:items-center sm:justify-between"
            >
              <span className={cn("min-w-0 truncate text-sm", !current && "text-muted-foreground")}>
                {student.full_name}
              </span>
              <span className="flex shrink-0 flex-wrap gap-1">
                {[undefined, ...rms].map((rm) => {
                  const selected = current === rm?.key
                  return (
                    <button
                      key={rm?.key ?? "none"}
                      type="button"
                      onClick={() => onChange(moveStudent(seating, student.id, rm?.key))}
                      className={cn(
                        "h-7 rounded-md px-2.5 text-xs font-medium transition-colors",
                        selected
                          ? rm
                            ? "bg-primary text-primary-foreground"
                            : "bg-muted text-foreground"
                          : "text-muted-foreground hover:bg-muted",
                      )}
                      aria-pressed={selected}
                    >
                      {rm ? rm.short : "Нет"}
                    </button>
                  )
                })}
              </span>
            </li>
          )
        })}
      </ul>
      <p className="text-xs text-muted-foreground">
        «Рассадить поровну» делит по РМ тех, кто уже рассажен (или всю группу, если пока никого).
        Обычно на РМ по два обучающегося.
      </p>
    </div>
  )
}
