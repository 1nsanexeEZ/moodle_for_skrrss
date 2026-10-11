import {
  Ellipsis,
  Eye,
  EyeOff,
  FileSpreadsheet,
  KeyRound,
  Pencil,
  Printer,
  RefreshCw,
  Search,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react"
import { useMemo, useState } from "react"
import { Link, useNavigate, useParams } from "react-router"
import { toast } from "sonner"

import { CodePill } from "@/components/CodePill"
import { ConfirmDialog } from "@/components/ConfirmDialog"
import { EmptyState } from "@/components/EmptyState"
import { GradeBadge } from "@/components/GradeBadge"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { StudentAvatar } from "@/components/StudentAvatar"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Input } from "@/components/ui/input"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { useDeleteStudent, useRegenerateCode } from "@/features/students/api"
import { ImportStudentsDialog } from "@/features/students/ImportStudentsDialog"
import { StudentFormDialog } from "@/features/students/StudentFormDialog"
import { NotFoundPage } from "@/features/misc/NotFoundPage"
import { errorText, isApiError } from "@/lib/api/client"
import { pluralize } from "@/lib/format"

import {
  useDeleteGroup,
  useGroup,
  useGroupStudents,
  useRegenerateGroupCodes,
  type StudentListItem,
} from "./api"
import { GroupFormDialog } from "./GroupFormDialog"

const STUDENT_FORMS = ["студент", "студента", "студентов"] as const

export function GroupPage() {
  const groupId = Number(useParams().groupId)
  const group = useGroup(groupId)
  const students = useGroupStudents(groupId)
  const navigate = useNavigate()

  const [showCodes, setShowCodes] = useState(false)
  const [filter, setFilter] = useState("")
  const [adding, setAdding] = useState(false)
  const [importing, setImporting] = useState(false)
  const [renaming, setRenaming] = useState(false)
  const [editing, setEditing] = useState<StudentListItem>()
  const [deletingStudent, setDeletingStudent] = useState<StudentListItem>()
  const [confirmGroupDelete, setConfirmGroupDelete] = useState(false)
  const [confirmRegenerateAll, setConfirmRegenerateAll] = useState(false)

  const deleteStudent = useDeleteStudent()
  const regenerateCode = useRegenerateCode()
  const regenerateAll = useRegenerateGroupCodes(groupId)
  const deleteGroup = useDeleteGroup()

  const filtered = useMemo(() => {
    const query = filter.trim().toLowerCase()
    const list = students.data ?? []
    return query ? list.filter((s) => s.full_name.toLowerCase().includes(query)) : list
  }, [students.data, filter])

  if (group.isError && isApiError(group.error, 404)) return <NotFoundPage />
  if (group.isPending || students.isPending) return <InlineLoader />
  if (group.isError) return <p className="text-destructive">{errorText(group.error)}</p>

  const name = group.data.name
  const count = students.data?.length ?? 0

  return (
    <>
      <PageHeader
        back={{ to: "/groups", label: "Все группы" }}
        title={`Группа ${name}`}
        description={pluralize(count, STUDENT_FORMS)}
        actions={
          <>
            <Button variant="outline" onClick={() => setImporting(true)}>
              <FileSpreadsheet />
              Импорт списка
            </Button>
            {count > 0 && (
              <Button variant="outline" asChild>
                <Link to={`/print/groups/${groupId}/codes`}>
                  <Printer />
                  Печать кодов
                </Link>
              </Button>
            )}
            <Button onClick={() => setAdding(true)}>
              <UserPlus />
              Добавить студента
            </Button>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" aria-label="Ещё">
                  <Ellipsis />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                <DropdownMenuItem onSelect={() => setRenaming(true)}>
                  <Pencil />
                  Переименовать группу
                </DropdownMenuItem>
                <DropdownMenuItem disabled={!count} onSelect={() => setConfirmRegenerateAll(true)}>
                  <RefreshCw />
                  Новые коды всей группе
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem
                  variant="destructive"
                  onSelect={() => setConfirmGroupDelete(true)}
                >
                  <Trash2 />
                  Удалить группу
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        }
      />

      {count === 0 ? (
        <EmptyState
          icon={Users}
          title="В группе пока нет студентов"
          description="Добавьте студентов по одному или вставьте готовый список ФИО — коды для входа появятся автоматически."
          actions={
            <>
              <Button variant="outline" onClick={() => setImporting(true)}>
                <FileSpreadsheet />
                Импортировать список
              </Button>
              <Button onClick={() => setAdding(true)}>
                <UserPlus />
                Добавить студента
              </Button>
            </>
          }
        />
      ) : (
        <div className="rounded-2xl border bg-card shadow-xs">
          <div className="flex flex-col gap-3 border-b p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative w-full sm:max-w-xs">
              <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                placeholder="Фильтр по ФИО"
                className="pl-9"
              />
            </div>
            <Tooltip>
              <TooltipTrigger asChild>
                <Button variant="outline" size="sm" onClick={() => setShowCodes((v) => !v)}>
                  {showCodes ? <EyeOff /> : <Eye />}
                  {showCodes ? "Скрыть коды" : "Показать коды"}
                </Button>
              </TooltipTrigger>
              <TooltipContent className="max-w-60">
                Коды скрыты по умолчанию, чтобы их не увидели, если экран выведен на проектор
              </TooltipContent>
            </Tooltip>
          </div>

          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="w-12 pl-4">№</TableHead>
                <TableHead>Студент</TableHead>
                <TableHead>Код для входа</TableHead>
                <TableHead className="text-center">Оценок</TableHead>
                <TableHead className="text-center">Средний балл</TableHead>
                <TableHead className="w-12" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {filtered.map((student, index) => (
                <TableRow
                  key={student.id}
                  className="cursor-pointer"
                  onClick={() => navigate(`/students/${student.id}`)}
                >
                  <TableCell className="pl-4 text-muted-foreground tabular">{index + 1}</TableCell>
                  <TableCell>
                    <div className="flex items-center gap-3">
                      <StudentAvatar name={student.full_name} />
                      <span className="font-medium">{student.full_name}</span>
                    </div>
                  </TableCell>
                  <TableCell>
                    <CodePill code={student.code} hidden={!showCodes} />
                  </TableCell>
                  <TableCell className="text-center text-muted-foreground tabular">
                    {student.grades_count || "—"}
                  </TableCell>
                  <TableCell className="text-center">
                    <GradeBadge value={student.average_grade} size="sm" />
                  </TableCell>
                  <TableCell onClick={(e) => e.stopPropagation()}>
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button variant="ghost" size="icon-sm" aria-label="Действия">
                          <Ellipsis />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem onSelect={() => setEditing(student)}>
                          <Pencil />
                          Изменить
                        </DropdownMenuItem>
                        <DropdownMenuItem
                          onSelect={() =>
                            regenerateCode.mutate(student.id, {
                              onSuccess: (s) =>
                                toast.success("Новый код создан", {
                                  description: `${s.short_name}: ${s.code}`,
                                }),
                              onError: (error) => toast.error(errorText(error)),
                            })
                          }
                        >
                          <KeyRound />
                          Новый код
                        </DropdownMenuItem>
                        <DropdownMenuSeparator />
                        <DropdownMenuItem
                          variant="destructive"
                          onSelect={() => setDeletingStudent(student)}
                        >
                          <Trash2 />
                          Удалить
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </TableCell>
                </TableRow>
              ))}
              {filtered.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="py-10 text-center text-muted-foreground">
                    Никого не нашли по запросу «{filter}»
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
      )}

      <StudentFormDialog open={adding} onOpenChange={setAdding} groupId={groupId} />
      <StudentFormDialog
        open={!!editing}
        onOpenChange={(open) => !open && setEditing(undefined)}
        groupId={groupId}
        student={editing}
      />
      <ImportStudentsDialog
        open={importing}
        onOpenChange={setImporting}
        groupId={groupId}
        groupName={name}
      />
      <GroupFormDialog open={renaming} onOpenChange={setRenaming} group={group.data} />

      <ConfirmDialog
        open={!!deletingStudent}
        onOpenChange={(open) => !open && setDeletingStudent(undefined)}
        title="Удалить студента?"
        description={`${deletingStudent?.full_name ?? ""} будет удалён вместе со всеми оценками.`}
        confirmLabel="Удалить"
        destructive
        pending={deleteStudent.isPending}
        onConfirm={() =>
          deletingStudent &&
          deleteStudent.mutate(deletingStudent.id, {
            onSuccess: () => {
              toast.success("Студент удалён")
              setDeletingStudent(undefined)
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
      <ConfirmDialog
        open={confirmRegenerateAll}
        onOpenChange={setConfirmRegenerateAll}
        title="Выдать новые коды всей группе?"
        description="Старые коды перестанут работать. Не забудьте распечатать и раздать новые карточки."
        confirmLabel="Сгенерировать"
        pending={regenerateAll.isPending}
        onConfirm={() =>
          regenerateAll.mutate(undefined, {
            onSuccess: () => {
              toast.success("Коды обновлены")
              setConfirmRegenerateAll(false)
              setShowCodes(true)
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
      <ConfirmDialog
        open={confirmGroupDelete}
        onOpenChange={setConfirmGroupDelete}
        title={`Удалить группу ${name}?`}
        description={
          count
            ? `Вместе с группой будут удалены ${pluralize(count, STUDENT_FORMS)} и все их оценки. Это действие нельзя отменить.`
            : "Группа пустая, её можно удалить без последствий."
        }
        confirmLabel="Удалить группу"
        destructive
        pending={deleteGroup.isPending}
        onConfirm={() =>
          deleteGroup.mutate(groupId, {
            onSuccess: () => {
              toast.success(`Группа ${name} удалена`)
              navigate("/groups", { replace: true })
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
    </>
  )
}
