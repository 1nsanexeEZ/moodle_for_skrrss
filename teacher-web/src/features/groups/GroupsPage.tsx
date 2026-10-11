import { ChevronRight, Ellipsis, Pencil, Plus, Trash2, Users } from "lucide-react"
import { useState } from "react"
import { Link, useNavigate } from "react-router"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/ConfirmDialog"
import { EmptyState } from "@/components/EmptyState"
import { PageHeader } from "@/components/PageHeader"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Skeleton } from "@/components/ui/skeleton"
import { errorText } from "@/lib/api/client"
import { formatDate, pluralize } from "@/lib/format"

import { useDeleteGroup, useGroups, type Group } from "./api"
import { GroupFormDialog } from "./GroupFormDialog"

const STUDENT_FORMS = ["студент", "студента", "студентов"] as const

function GroupCard({
  group,
  onRename,
  onDelete,
}: {
  group: Group
  onRename: () => void
  onDelete: () => void
}) {
  return (
    <div className="group relative rounded-2xl border bg-card p-5 shadow-xs transition-all hover:-translate-y-0.5 hover:shadow-md">
      <Link
        to={`/groups/${group.id}`}
        className="absolute inset-0 rounded-2xl"
        aria-label={`Группа ${group.name}`}
      />
      <div className="flex items-start justify-between">
        <div>
          <div className="text-xs font-medium tracking-wider text-muted-foreground uppercase">
            Группа
          </div>
          <div className="mt-1 text-3xl font-semibold tracking-tight">{group.name}</div>
        </div>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" className="relative z-10" aria-label="Действия">
              <Ellipsis />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={onRename}>
              <Pencil />
              Переименовать
            </DropdownMenuItem>
            <DropdownMenuItem variant="destructive" onSelect={onDelete}>
              <Trash2 />
              Удалить
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
      <div className="mt-6 flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm">
          <span className="flex size-7 items-center justify-center rounded-lg bg-accent text-accent-foreground">
            <Users className="size-4" />
          </span>
          <span className="font-medium">{pluralize(group.student_count, STUDENT_FORMS)}</span>
        </div>
        <ChevronRight className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
      </div>
      <div className="mt-3 text-xs text-muted-foreground">
        Создана {formatDate(group.created_at)}
      </div>
    </div>
  )
}

export function GroupsPage() {
  const { data: groups, isPending } = useGroups()
  const deleteGroup = useDeleteGroup()
  const navigate = useNavigate()
  const [creating, setCreating] = useState(false)
  const [renaming, setRenaming] = useState<Group>()
  const [deleting, setDeleting] = useState<Group>()

  const totalStudents = groups?.reduce((sum, g) => sum + g.student_count, 0) ?? 0

  return (
    <>
      <PageHeader
        title="Группы и студенты"
        description={
          groups?.length
            ? `${pluralize(groups.length, ["группа", "группы", "групп"])} · ${pluralize(totalStudents, STUDENT_FORMS)}`
            : "Студенты, их коды для входа и оценки"
        }
        actions={
          <Button onClick={() => setCreating(true)}>
            <Plus />
            Новая группа
          </Button>
        }
      />

      {isPending ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 3 }, (_, i) => (
            <Skeleton key={i} className="h-44 rounded-2xl" />
          ))}
        </div>
      ) : !groups?.length ? (
        <EmptyState
          icon={Users}
          title="Пока нет ни одной группы"
          description="Создайте группу, добавьте студентов списком — и у каждого появится свой код для входа в приложение."
          actions={
            <Button onClick={() => setCreating(true)}>
              <Plus />
              Создать первую группу
            </Button>
          }
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {groups.map((group) => (
            <GroupCard
              key={group.id}
              group={group}
              onRename={() => setRenaming(group)}
              onDelete={() => setDeleting(group)}
            />
          ))}
          <button
            type="button"
            onClick={() => setCreating(true)}
            className="flex min-h-44 flex-col items-center justify-center gap-2 rounded-2xl border border-dashed text-sm font-medium text-muted-foreground transition-colors hover:border-primary/40 hover:text-primary"
          >
            <Plus className="size-5" />
            Добавить группу
          </button>
        </div>
      )}

      <GroupFormDialog
        open={creating}
        onOpenChange={setCreating}
        onCreated={(group) => navigate(`/groups/${group.id}`)}
      />
      <GroupFormDialog
        open={!!renaming}
        onOpenChange={(open) => !open && setRenaming(undefined)}
        group={renaming}
      />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(open) => !open && setDeleting(undefined)}
        title={`Удалить группу ${deleting?.name ?? ""}?`}
        description={
          deleting?.student_count
            ? `Вместе с группой будут удалены ${pluralize(deleting.student_count, STUDENT_FORMS)} и все их оценки. Это действие нельзя отменить.`
            : "Группа пустая, её можно удалить без последствий."
        }
        confirmLabel="Удалить"
        destructive
        pending={deleteGroup.isPending}
        onConfirm={() =>
          deleting &&
          deleteGroup.mutate(deleting.id, {
            onSuccess: () => {
              toast.success(`Группа ${deleting.name} удалена`)
              setDeleting(undefined)
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
    </>
  )
}
