import { zodResolver } from "@hookform/resolvers/zod"
import { LoaderCircle } from "lucide-react"
import { useEffect } from "react"
import { useForm } from "react-hook-form"
import { toast } from "sonner"
import { z } from "zod"

import { FormField } from "@/components/FormField"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { errorText } from "@/lib/api/client"

import { useCreateGroup, useRenameGroup, type Group } from "./api"

const schema = z.object({
  name: z.string().trim().min(1, "Введите название группы").max(50, "Не длиннее 50 символов"),
})

type GroupFormDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Если передана — диалог переименования. */
  group?: Group
  onCreated?: (group: Group) => void
}

export function GroupFormDialog({ open, onOpenChange, group, onCreated }: GroupFormDialogProps) {
  const create = useCreateGroup()
  const rename = useRenameGroup()
  const mutation = group ? rename : create
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { name: group?.name ?? "" },
  })

  const resetCreate = create.reset
  const resetRename = rename.reset
  useEffect(() => {
    if (!open) return
    form.reset({ name: group?.name ?? "" })
    resetCreate()
    resetRename()
  }, [open, group, form, resetCreate, resetRename])

  const onSubmit = form.handleSubmit(({ name }) => {
    if (group) {
      rename.mutate(
        { groupId: group.id, name },
        {
          onSuccess: () => {
            toast.success("Группа переименована")
            onOpenChange(false)
          },
        },
      )
    } else {
      create.mutate(name, {
        onSuccess: (created) => {
          toast.success(`Группа ${created.name} создана`)
          onOpenChange(false)
          onCreated?.(created)
        },
      })
    }
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <form onSubmit={onSubmit} noValidate>
          <DialogHeader>
            <DialogTitle>{group ? "Переименовать группу" : "Новая группа"}</DialogTitle>
            <DialogDescription>
              {group
                ? "Студенты и оценки останутся на месте."
                : "Например, номер группы: 333. Студентов можно будет добавить сразу после."}
            </DialogDescription>
          </DialogHeader>
          <div className="py-6">
            <FormField
              label="Название"
              htmlFor="group-name"
              error={
                form.formState.errors.name?.message ??
                (mutation.isError ? errorText(mutation.error) : undefined)
              }
            >
              <Input id="group-name" placeholder="333" autoFocus {...form.register("name")} />
            </FormField>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Отмена
            </Button>
            <Button type="submit" disabled={mutation.isPending}>
              {mutation.isPending && <LoaderCircle className="animate-spin" />}
              {group ? "Сохранить" : "Создать группу"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
