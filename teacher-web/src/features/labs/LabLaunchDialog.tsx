import { ArrowRight, FlaskConical, LoaderCircle, Plus, Trash2, Users } from "lucide-react"
import { useMemo, useState } from "react"
import { useNavigate } from "react-router"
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
import { DISCIPLINES } from "@/features/disciplines/disciplines"
import { useGroups } from "@/features/groups/api"
import { errorText } from "@/lib/api/client"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useLabGroupStudents, useStartLab, type Lab } from "./api"

type LabLaunchDialogProps = {
  lab: Lab | undefined
  open: boolean
  onOpenChange: (open: boolean) => void
}

function LaunchBody({ lab, onClose }: { lab: Lab; onClose: () => void }) {
  const { data: groups, isPending: groupsPending } = useGroups()
  const startLab = useStartLab()
  const navigate = useNavigate()
  const [groupId, setGroupId] = useState<number>()
  const { data: students, isPending: studentsPending } = useLabGroupStudents(groupId)
  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [pairs, setPairs] = useState<number[][]>([])

  const pairedIds = useMemo(() => new Set(pairs.flat()), [pairs])
  const pairsReady = pairs.length > 0

  function selectGroup(value: string) {
    setGroupId(value ? Number(value) : undefined)
    setSelectedIds([])
    setPairs([])
  }

  function toggleStudent(studentId: number) {
    if (pairedIds.has(studentId)) return
    setSelectedIds((current) =>
      current.includes(studentId)
        ? current.filter((id) => id !== studentId)
        : current.length < lab.team_size
          ? [...current, studentId]
          : current,
    )
  }

  function createPair() {
    if (selectedIds.length !== lab.team_size) return
    setPairs((current) => [...current, selectedIds])
    setSelectedIds([])
  }

  function removePair(index: number) {
    setPairs((current) => current.filter((_, pairIndex) => pairIndex !== index))
  }

  function submit() {
    if (groupId === undefined || pairs.length === 0) return
    startLab.mutate(
      {
        lab_key: lab.key,
        group_id: groupId,
        pairs: pairs.map((student_ids) => ({ student_ids })),
        modem_pairs: [],
        // Среда связи нужна только лабораторной с модемами, здесь сервер её не читает.
        link: { medium: "bus", translation_khz: 0 },
        allow_without_admission: false,
        hint_mode: "training",
      },
      {
        onSuccess: (launch) => {
          toast.success("Практическое занятие начато")
          onClose()
          navigate(`/labs/launches/${launch.id}`)
        },
        onError: (error) => toast.error(errorText(error)),
      },
    )
  }

  return (
    <>
      <div className="space-y-5 py-2">
        <label className="block space-y-2">
          <span className="text-sm font-medium">Группа</span>
          <select
            value={groupId ?? ""}
            onChange={(event) => selectGroup(event.target.value)}
            disabled={groupsPending || startLab.isPending}
            className="h-10 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <option value="">Выберите группу</option>
            {groups?.map((group) => (
              <option key={group.id} value={group.id}>
                Группа {group.name} ·{" "}
                {pluralize(group.student_count, ["студент", "студента", "студентов"])}
              </option>
            ))}
          </select>
        </label>

        {!groupsPending && !groups?.length && (
          <p className="rounded-xl border border-dashed p-4 text-sm text-muted-foreground">
            Сначала создайте группу и добавьте в неё студентов.
          </p>
        )}

        {groupId !== undefined && (
          <div className="grid gap-4 lg:grid-cols-[1fr_0.85fr]">
            <section className="min-w-0 space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h3 className="text-sm font-semibold">Участники</h3>
                  <p className="text-xs text-muted-foreground">
                    Выберите {pluralize(lab.team_size, ["студент", "студента", "студентов"])} и
                    соберите пару
                  </p>
                </div>
                <span className="text-xs text-muted-foreground">
                  {selectedIds.length}/{lab.team_size} выбрано
                </span>
              </div>

              <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                {studentsPending ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">
                    Загружаем список…
                  </p>
                ) : students?.length ? (
                  students.map((student) => {
                    const selected = selectedIds.includes(student.id)
                    const paired = pairedIds.has(student.id)
                    return (
                      <button
                        key={student.id}
                        type="button"
                        disabled={paired || startLab.isPending}
                        onClick={() => toggleStudent(student.id)}
                        className={cn(
                          "flex w-full items-center gap-3 rounded-xl border p-3 text-left transition-colors",
                          selected && "border-primary bg-primary/5 ring-1 ring-primary/30",
                          paired && "cursor-not-allowed opacity-50",
                          !selected && !paired && "hover:bg-muted/60",
                        )}
                      >
                        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
                          <Users className="size-4" />
                        </span>
                        <span className="min-w-0 flex-1 truncate text-sm font-medium">
                          {student.full_name}
                        </span>
                        {paired && <span className="text-xs text-muted-foreground">В паре</span>}
                      </button>
                    )
                  })
                ) : (
                  <p className="rounded-xl border border-dashed p-4 text-sm text-muted-foreground">
                    В этой группе пока нет студентов.
                  </p>
                )}
              </div>

              <Button
                type="button"
                variant="outline"
                className="w-full"
                disabled={selectedIds.length !== lab.team_size || startLab.isPending}
                onClick={createPair}
              >
                <Plus />
                Создать пару
              </Button>
            </section>

            <section className="min-w-0 space-y-3">
              <div>
                <h3 className="text-sm font-semibold">Пары занятия</h3>
                <p className="text-xs text-muted-foreground">
                  Не включённые в пары студенты не участвуют
                </p>
              </div>
              {pairs.length ? (
                <div className="space-y-2">
                  {pairs.map((pair, index) => {
                    const members = students?.filter((student) => pair.includes(student.id)) ?? []
                    return (
                      <div
                        key={pair.join("-")}
                        className="flex items-center gap-3 rounded-xl border bg-card p-3"
                      >
                        <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-xs font-semibold text-primary">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <div className="min-w-0 flex-1 space-y-0.5 text-sm">
                          {members.map((member) => (
                            <div key={member.id} className="truncate font-medium">
                              {member.full_name}
                            </div>
                          ))}
                        </div>
                        <Button
                          type="button"
                          size="icon-sm"
                          variant="ghost"
                          aria-label={`Удалить пару ${index + 1}`}
                          disabled={startLab.isPending}
                          onClick={() => removePair(index)}
                        >
                          <Trash2 />
                        </Button>
                      </div>
                    )
                  })}
                </div>
              ) : (
                <div className="flex min-h-32 flex-col items-center justify-center rounded-xl border border-dashed p-4 text-center">
                  <Users className="mb-2 size-5 text-muted-foreground" />
                  <p className="text-sm font-medium">Пары ещё не созданы</p>
                  <p className="mt-1 text-xs text-muted-foreground">Можно начать с одной пары</p>
                </div>
              )}
              <div className="rounded-xl bg-muted/60 p-3 text-xs text-muted-foreground">
                В работе: {pluralize(pairedIds.size, ["студент", "студента", "студентов"])} ·{" "}
                {pluralize(pairs.length, ["пара", "пары", "пар"])}
              </div>
            </section>
          </div>
        )}
      </div>

      <DialogFooter className="gap-2">
        <Button type="button" variant="outline" onClick={onClose} disabled={startLab.isPending}>
          Отмена
        </Button>
        <Button onClick={submit} disabled={!pairsReady || startLab.isPending}>
          {startLab.isPending ? <LoaderCircle className="animate-spin" /> : <ArrowRight />}
          Начать занятие
        </Button>
      </DialogFooter>
    </>
  )
}

export function LabLaunchDialog({ lab, open, onOpenChange }: LabLaunchDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[calc(100svh-2rem)] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FlaskConical className="size-5 text-primary" />
            Подготовка занятия
          </DialogTitle>
          <DialogDescription>
            {lab
              ? `${DISCIPLINES[lab.discipline].title} · ${lab.title}. Выберите группу и сформируйте пары.`
              : ""}
          </DialogDescription>
        </DialogHeader>
        {open && lab && <LaunchBody key={lab.key} lab={lab} onClose={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  )
}
