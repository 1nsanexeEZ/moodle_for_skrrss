import { LoaderCircle, Users } from "lucide-react"
import { useState } from "react"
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
import { useGroups } from "@/features/groups/api"
import { errorText } from "@/lib/api/client"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useLaunchSession, type TestListItem } from "./api"

const STUDENT_FORMS = ["студент", "студента", "студентов"] as const

type LaunchDialogProps = {
  test: TestListItem | undefined
  open: boolean
  onOpenChange: (open: boolean) => void
}

/** Тело диалога монтируется заново на каждом открытии — выбор группы и ошибка сбрасываются сами. */
function LaunchBody({ test, onClose }: { test: TestListItem; onClose: () => void }) {
  const { data: groups, isPending } = useGroups()
  const launch = useLaunchSession()
  const navigate = useNavigate()
  const [groupId, setGroupId] = useState<number>()

  const onSubmit = () => {
    if (groupId === undefined) return
    launch.mutate(
      { test_id: test.id, group_id: groupId },
      {
        onSuccess: (session) => {
          toast.success("Тест запущен для группы")
          onClose()
          navigate(`/tests/sessions/${session.id}`)
        },
        onError: (error) => toast.error(errorText(error)),
      },
    )
  }

  return (
    <>
      <div className="py-6">
        {isPending ? (
          <p className="text-sm text-muted-foreground">Загружаем группы…</p>
        ) : !groups?.length ? (
          <p className="text-sm text-muted-foreground">Сначала создайте группу со студентами.</p>
        ) : (
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            {groups.map((group) => {
              const active = group.id === groupId
              return (
                <button
                  key={group.id}
                  type="button"
                  onClick={() => setGroupId(group.id)}
                  className={cn(
                    "flex flex-col items-start gap-1 rounded-xl border p-3 text-left transition-all",
                    active ? "border-primary ring-2 ring-primary/40 ring-inset" : "hover:bg-muted",
                  )}
                >
                  <span className="flex items-center gap-1.5 text-lg font-semibold">
                    <Users className="size-4 text-muted-foreground" />
                    {group.name}
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {pluralize(group.student_count, STUDENT_FORMS)}
                  </span>
                </button>
              )
            })}
          </div>
        )}
        {launch.isError && (
          <p className="mt-4 text-sm text-destructive">{errorText(launch.error)}</p>
        )}
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          Отмена
        </Button>
        <Button onClick={onSubmit} disabled={groupId === undefined || launch.isPending}>
          {launch.isPending && <LoaderCircle className="animate-spin" />}
          Запустить
        </Button>
      </DialogFooter>
    </>
  )
}

export function LaunchDialog({ test, open, onOpenChange }: LaunchDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Запустить тест для группы</DialogTitle>
          <DialogDescription>{test ? `«${test.title}»` : ""}</DialogDescription>
        </DialogHeader>
        {open && test && <LaunchBody test={test} onClose={() => onOpenChange(false)} />}
      </DialogContent>
    </Dialog>
  )
}
