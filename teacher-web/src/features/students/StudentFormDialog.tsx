import { zodResolver } from "@hookform/resolvers/zod"
import { LoaderCircle } from "lucide-react"
import { useEffect } from "react"
import { Controller, useForm } from "react-hook-form"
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { useCreateStudent, useGroups } from "@/features/groups/api"
import { errorText } from "@/lib/api/client"

import { useUpdateStudent } from "./api"

const namePart = (message: string) => z.string().trim().min(1, message).max(100, "Слишком длинно")

const schema = z.object({
  last_name: namePart("Введите фамилию"),
  first_name: namePart("Введите имя"),
  middle_name: z.string().trim().max(100, "Слишком длинно"),
  group_id: z.string(),
})

type FormValues = z.infer<typeof schema>

type EditableStudent = {
  id: number
  group_id: number
  last_name: string
  first_name: string
  middle_name: string | null
}

type StudentFormDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  groupId: number
  /** Если передан — редактирование, иначе добавление в группу groupId. */
  student?: EditableStudent
}

export function StudentFormDialog({
  open,
  onOpenChange,
  groupId,
  student,
}: StudentFormDialogProps) {
  const create = useCreateStudent(groupId)
  const update = useUpdateStudent()
  const { data: groups } = useGroups()
  const mutation = student ? update : create

  const form = useForm<FormValues>({ resolver: zodResolver(schema) })
  const { errors } = form.formState

  const resetCreate = create.reset
  const resetUpdate = update.reset
  useEffect(() => {
    if (!open) return
    form.reset({
      last_name: student?.last_name ?? "",
      first_name: student?.first_name ?? "",
      middle_name: student?.middle_name ?? "",
      group_id: String(student?.group_id ?? groupId),
    })
    resetCreate()
    resetUpdate()
  }, [open, student, groupId, form, resetCreate, resetUpdate])

  const onSubmit = form.handleSubmit((values) => {
    const name = {
      last_name: values.last_name,
      first_name: values.first_name,
      middle_name: values.middle_name || null,
    }
    if (student) {
      update.mutate(
        { studentId: student.id, body: { ...name, group_id: Number(values.group_id) } },
        {
          onSuccess: () => {
            toast.success("Изменения сохранены")
            onOpenChange(false)
          },
        },
      )
    } else {
      create.mutate(name, {
        onSuccess: (created) => {
          toast.success("Студент добавлен", {
            description: `${created.short_name} — код для входа ${created.code}`,
          })
          form.reset({ last_name: "", first_name: "", middle_name: "", group_id: String(groupId) })
          form.setFocus("last_name")
        },
      })
    }
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <form onSubmit={onSubmit} noValidate>
          <DialogHeader>
            <DialogTitle>{student ? "Изменить данные студента" : "Добавить студента"}</DialogTitle>
            <DialogDescription>
              {student
                ? "Код для входа при этом не меняется."
                : "Код для входа сгенерируется автоматически. Окно не закроется — можно добавить следующего."}
            </DialogDescription>
          </DialogHeader>

          <div className="grid gap-4 py-6 sm:grid-cols-2">
            <FormField
              label="Фамилия"
              htmlFor="last_name"
              error={errors.last_name?.message}
              className="sm:col-span-2"
            >
              <Input id="last_name" autoFocus {...form.register("last_name")} />
            </FormField>
            <FormField label="Имя" htmlFor="first_name" error={errors.first_name?.message}>
              <Input id="first_name" {...form.register("first_name")} />
            </FormField>
            <FormField
              label="Отчество"
              htmlFor="middle_name"
              optional
              error={errors.middle_name?.message}
            >
              <Input id="middle_name" {...form.register("middle_name")} />
            </FormField>
            {student && groups && (
              <FormField label="Группа" htmlFor="group_id" className="sm:col-span-2">
                <Controller
                  control={form.control}
                  name="group_id"
                  render={({ field }) => (
                    <Select value={field.value} onValueChange={field.onChange}>
                      <SelectTrigger id="group_id" className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        {groups.map((g) => (
                          <SelectItem key={g.id} value={String(g.id)}>
                            Группа {g.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  )}
                />
              </FormField>
            )}
          </div>

          {mutation.isError && (
            <p className="mb-4 text-sm text-destructive">{errorText(mutation.error)}</p>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              {student ? "Отмена" : "Готово"}
            </Button>
            <Button type="submit" disabled={mutation.isPending}>
              {mutation.isPending && <LoaderCircle className="animate-spin" />}
              {student ? "Сохранить" : "Добавить"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
