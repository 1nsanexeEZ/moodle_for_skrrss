import { Ellipsis, Eye, EyeOff, GraduationCap, KeyRound, Pencil, Plus, Trash2 } from "lucide-react"
import { useState } from "react"
import { Link, useNavigate, useParams } from "react-router"
import { toast } from "sonner"

import { CodePill } from "@/components/CodePill"
import { ConfirmDialog } from "@/components/ConfirmDialog"
import { EmptyState } from "@/components/EmptyState"
import { GradeBadge } from "@/components/GradeBadge"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { StudentAvatar } from "@/components/StudentAvatar"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { NotFoundPage } from "@/features/misc/NotFoundPage"
import { errorText, isApiError } from "@/lib/api/client"
import { formatDate, pluralize } from "@/lib/format"

import {
  useDeleteGrade,
  useDeleteStudent,
  useGrades,
  useRegenerateCode,
  useStudent,
  type Grade,
} from "./api"
import { GradeFormDialog } from "./GradeFormDialog"
import { StudentFormDialog } from "./StudentFormDialog"

const SOURCE_LABELS: Record<Grade["source_type"], string> = {
  manual: "Вручную",
  test: "Тест",
  lab: "Практическое занятие",
}

function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-xl bg-muted/50 px-4 py-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 text-lg font-semibold">{children}</div>
    </div>
  )
}

export function StudentPage() {
  const studentId = Number(useParams().studentId)
  const student = useStudent(studentId)
  const grades = useGrades(studentId)
  const navigate = useNavigate()

  const [showCode, setShowCode] = useState(false)
  const [editing, setEditing] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const [gradeDialog, setGradeDialog] = useState<{ grade?: Grade } | null>(null)
  const [deletingGrade, setDeletingGrade] = useState<Grade>()

  const regenerate = useRegenerateCode()
  const deleteStudent = useDeleteStudent()
  const deleteGrade = useDeleteGrade()

  if (student.isError && isApiError(student.error, 404)) return <NotFoundPage />
  if (student.isPending) return <InlineLoader />
  if (student.isError) return <p className="text-destructive">{errorText(student.error)}</p>

  const s = student.data

  return (
    <>
      <PageHeader
        back={{ to: `/groups/${s.group.id}`, label: `Группа ${s.group.name}` }}
        title={
          <span className="flex items-center gap-4">
            <StudentAvatar name={s.full_name} size="lg" />
            <span className="min-w-0">
              <span className="block truncate">{s.full_name}</span>
              <Link
                to={`/groups/${s.group.id}`}
                className="mt-1 block text-sm font-normal text-muted-foreground hover:text-foreground"
              >
                Группа {s.group.name}
              </Link>
            </span>
          </span>
        }
        actions={
          <>
            <Button variant="outline" onClick={() => setEditing(true)}>
              <Pencil />
              Изменить
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" aria-label="Ещё">
                  <Ellipsis />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem
                  onSelect={() =>
                    regenerate.mutate(s.id, {
                      onSuccess: (updated) => {
                        setShowCode(true)
                        toast.success("Новый код создан", { description: updated.code })
                      },
                      onError: (error) => toast.error(errorText(error)),
                    })
                  }
                >
                  <KeyRound />
                  Выдать новый код
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem variant="destructive" onSelect={() => setConfirmDelete(true)}>
                  <Trash2 />
                  Удалить студента
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <section className="order-2 rounded-2xl border bg-card shadow-xs lg:order-1">
          <div className="flex items-center justify-between border-b px-5 py-4">
            <div>
              <h2 className="font-semibold">Оценки</h2>
              <p className="text-xs text-muted-foreground">
                {grades.data?.length
                  ? pluralize(grades.data.length, ["оценка", "оценки", "оценок"])
                  : "Пока нет оценок"}
              </p>
            </div>
            <Button size="sm" onClick={() => setGradeDialog({})}>
              <Plus />
              Поставить оценку
            </Button>
          </div>

          {grades.isPending ? (
            <InlineLoader />
          ) : !grades.data?.length ? (
            <EmptyState
              icon={GraduationCap}
              title="Оценок пока нет"
              description="Здесь появятся оценки за тесты и практические занятия, а также выставленные вручную."
              className="m-5 border-none"
            />
          ) : (
            <ul className="divide-y">
              {grades.data.map((grade) => (
                <li key={grade.id} className="group flex items-start gap-4 px-5 py-4">
                  <GradeBadge value={grade.value} size="md" />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium">{grade.title}</span>
                      <Badge variant="secondary" className="font-normal">
                        {SOURCE_LABELS[grade.source_type]}
                      </Badge>
                    </div>
                    {grade.comment && (
                      <p className="mt-0.5 text-sm text-muted-foreground">{grade.comment}</p>
                    )}
                    <p className="mt-1 text-xs text-muted-foreground">
                      {formatDate(grade.created_at)}
                    </p>
                  </div>
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button variant="ghost" size="icon-sm" aria-label="Действия с оценкой">
                        <Ellipsis />
                      </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem onSelect={() => setGradeDialog({ grade })}>
                        <Pencil />
                        Изменить
                      </DropdownMenuItem>
                      <DropdownMenuItem
                        variant="destructive"
                        onSelect={() => setDeletingGrade(grade)}
                      >
                        <Trash2 />
                        Удалить
                      </DropdownMenuItem>
                    </DropdownMenuContent>
                  </DropdownMenu>
                </li>
              ))}
            </ul>
          )}
        </section>

        <aside className="order-1 space-y-4 lg:order-2">
          <div className="space-y-4 rounded-2xl border bg-card p-5 shadow-xs">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold">Код для входа</h2>
              <Button
                variant="ghost"
                size="icon-sm"
                onClick={() => setShowCode((v) => !v)}
                aria-label={showCode ? "Скрыть код" : "Показать код"}
              >
                {showCode ? <EyeOff /> : <Eye />}
              </Button>
            </div>
            <CodePill code={s.code} hidden={!showCode} size="lg" />
            <p className="text-xs text-muted-foreground">
              Студент вводит этот код в приложении Heimdall Student после выбора группы и своей
              фамилии.
            </p>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Stat label="Средний балл">
              <GradeBadge value={s.average_grade} size="sm" />
            </Stat>
            <Stat label="Оценок">{s.grades_count}</Stat>
          </div>
          <p className="px-1 text-xs text-muted-foreground">
            В системе с {formatDate(s.created_at)}
          </p>
        </aside>
      </div>

      <StudentFormDialog
        open={editing}
        onOpenChange={setEditing}
        groupId={s.group.id}
        student={s}
      />
      <GradeFormDialog
        open={!!gradeDialog}
        onOpenChange={(open) => !open && setGradeDialog(null)}
        studentId={s.id}
        studentName={s.full_name}
        grade={gradeDialog?.grade}
      />
      <ConfirmDialog
        open={!!deletingGrade}
        onOpenChange={(open) => !open && setDeletingGrade(undefined)}
        title="Удалить оценку?"
        description={`«${deletingGrade?.title ?? ""}» — ${deletingGrade?.value ?? ""}`}
        confirmLabel="Удалить"
        destructive
        pending={deleteGrade.isPending}
        onConfirm={() =>
          deletingGrade &&
          deleteGrade.mutate(deletingGrade.id, {
            onSuccess: () => {
              toast.success("Оценка удалена")
              setDeletingGrade(undefined)
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title="Удалить студента?"
        description={`${s.full_name} будет удалён вместе со всеми оценками. Это действие нельзя отменить.`}
        confirmLabel="Удалить"
        destructive
        pending={deleteStudent.isPending}
        onConfirm={() =>
          deleteStudent.mutate(s.id, {
            onSuccess: () => {
              toast.success("Студент удалён")
              navigate(`/groups/${s.group.id}`, { replace: true })
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
    </>
  )
}
