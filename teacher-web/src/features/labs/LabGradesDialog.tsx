import { LoaderCircle, NotebookPen } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { errorText } from "@/lib/api/client"
import { pluralize } from "@/lib/format"
import { gradeStyle } from "@/lib/grades"
import { cn } from "@/lib/utils"

import { useGradeLab, type LabLaunch } from "./api"

const VALUES = [5, 4, 3, 2] as const

type LabGradesDialogProps = {
  launch: LabLaunch
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function LabGradesDialog({ launch, open, onOpenChange }: LabGradesDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        {open && <GradesBody launch={launch} onClose={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  )
}

/**
 * Оценка студента в диалоге: из журнала, иначе предложенная по его собственному проценту
 * (проверки его модема). Кто ничего не сделал, скорее всего, отсутствовал — двойку ставят
 * только явно. Паре, чьи модемы не сбросили после прошлой группы, процент достался без
 * работы — тоже только явно.
 */
function initialGrades(launch: LabLaunch): Record<number, number | null> {
  return Object.fromEntries(
    launch.pairs.flatMap((pair) =>
      pair.members.map((member) => [
        member.student_id,
        member.grade ??
          (member.best_percent > 0 && pair.start_percent === 0
            ? (member.suggested_grade ?? null)
            : null),
      ]),
    ),
  )
}

function GradesBody({ launch, onClose }: { launch: LabLaunch; onClose: () => void }) {
  const [grades, setGrades] = useState(() => initialGrades(launch))
  const gradeLab = useGradeLab(launch.id)
  const chosen = Object.entries(grades).filter(([, value]) => value !== null)

  function submit() {
    gradeLab.mutate(
      {
        grades: chosen.map(([studentId, value]) => ({
          student_id: Number(studentId),
          value: value as number,
        })),
      },
      {
        onSuccess: () => {
          toast.success(
            `В журнал записано ${pluralize(chosen.length, ["оценка", "оценки", "оценок"])}`,
          )
          onClose()
        },
        onError: (error) => toast.error(errorText(error)),
      },
    )
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>Оценки в журнал</DialogTitle>
        <DialogDescription>
          Каждому предложена оценка по его лучшему проценту за запуск — по проверкам его модема: от
          90&nbsp;% — 5, от 75&nbsp;% — 4, от 60&nbsp;% — 3. Поправьте, если нужно. Повторная запись
          заменит оценку за эту лабораторную.
        </DialogDescription>
      </DialogHeader>

      <div className="-mx-1 max-h-[60vh] space-y-4 overflow-y-auto px-1 py-2">
        {launch.pairs.map((pair) => (
          <section key={pair.id}>
            <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
              <span className="font-semibold text-foreground">Пара {pair.position}</span>
              <span>пара: лучший результат {pair.best_percent} %</span>
            </div>
            {pair.start_percent > 0 && (
              <p className="mt-1 text-[11px] text-warning">
                На старте уже было {pair.start_percent} % — модемы не сбросили после прошлой группы,
                оценка не выбрана.
              </p>
            )}
            <ul className="mt-2 space-y-2">
              {pair.members.map((member) => {
                const value = grades[member.student_id] ?? null
                return (
                  <li
                    key={member.student_id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-muted/40 px-3 py-2"
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-sm font-medium">{member.full_name}</span>
                      <span className="text-[11px] text-muted-foreground">
                        лично {member.best_percent} %
                        {member.suggested_grade != null &&
                          ` · предложено ${member.suggested_grade}`}
                        {" · "}
                        {member.grade != null ? `в журнале: ${member.grade}` : "в журнале пока нет"}
                      </span>
                    </span>
                    <span
                      className="flex gap-1"
                      role="radiogroup"
                      aria-label={`Оценка: ${member.full_name}`}
                    >
                      {VALUES.map((grade) => (
                        <button
                          key={grade}
                          type="button"
                          role="radio"
                          aria-checked={value === grade}
                          onClick={() =>
                            setGrades((current) => ({ ...current, [member.student_id]: grade }))
                          }
                          className={cn(
                            "size-8 rounded-lg border text-sm font-semibold transition-all",
                            value === grade
                              ? cn("ring-2 ring-inset", gradeStyle(grade))
                              : "bg-card hover:bg-muted",
                          )}
                        >
                          {grade}
                        </button>
                      ))}
                      <button
                        type="button"
                        role="radio"
                        aria-checked={value === null}
                        title="Не ставить"
                        onClick={() =>
                          setGrades((current) => ({ ...current, [member.student_id]: null }))
                        }
                        className={cn(
                          "size-8 rounded-lg border text-sm text-muted-foreground transition-all",
                          value === null ? "ring-2 ring-ring ring-inset" : "bg-card hover:bg-muted",
                        )}
                      >
                        —
                      </button>
                    </span>
                  </li>
                )
              })}
            </ul>
          </section>
        ))}
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Отмена
        </Button>
        <Button disabled={!chosen.length || gradeLab.isPending} onClick={submit}>
          {gradeLab.isPending ? <LoaderCircle className="animate-spin" /> : <NotebookPen />}
          Записать {chosen.length ? `(${chosen.length})` : ""}
        </Button>
      </DialogFooter>
    </>
  )
}
