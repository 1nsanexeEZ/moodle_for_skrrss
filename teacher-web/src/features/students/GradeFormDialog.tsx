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
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { errorText } from "@/lib/api/client"
import { gradeStyle } from "@/lib/grades"
import { cn } from "@/lib/utils"

import { useAddGrade, useUpdateGrade, type Grade } from "./api"

const GRADES = [
  { value: 5, label: "Отлично" },
  { value: 4, label: "Хорошо" },
  { value: 3, label: "Удовл." },
  { value: 2, label: "Неудовл." },
] as const

const TITLE_SUGGESTIONS = [
  "Лабораторная работа",
  "Допуск к лабораторной",
  "Контрольная работа",
  "Ответ у доски",
  "Зачёт",
]

const schema = z.object({
  value: z.number({ error: "Выберите оценку" }).int().min(2).max(5),
  title: z.string().trim().min(1, "За что оценка?").max(200, "Слишком длинно"),
  comment: z.string().trim().max(1000, "Слишком длинно"),
})

type FormValues = z.infer<typeof schema>

type GradeFormDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  studentId: number
  studentName: string
  grade?: Grade
}

export function GradeFormDialog({
  open,
  onOpenChange,
  studentId,
  studentName,
  grade,
}: GradeFormDialogProps) {
  const add = useAddGrade(studentId)
  const update = useUpdateGrade()
  const mutation = grade ? update : add
  const form = useForm<FormValues>({ resolver: zodResolver(schema) })
  const { errors } = form.formState

  const resetAdd = add.reset
  const resetUpdate = update.reset
  useEffect(() => {
    if (!open) return
    form.reset({
      value: grade?.value ?? (undefined as unknown as number),
      title: grade?.title ?? "",
      comment: grade?.comment ?? "",
    })
    resetAdd()
    resetUpdate()
  }, [open, grade, form, resetAdd, resetUpdate])

  const onSubmit = form.handleSubmit((values) => {
    const body = { ...values, comment: values.comment || null }
    const onSuccess = () => {
      toast.success(grade ? "Оценка изменена" : `Оценка ${values.value} выставлена`)
      onOpenChange(false)
    }
    if (grade) update.mutate({ gradeId: grade.id, body }, { onSuccess })
    else add.mutate(body, { onSuccess })
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <form onSubmit={onSubmit} noValidate>
          <DialogHeader>
            <DialogTitle>{grade ? "Изменить оценку" : "Поставить оценку"}</DialogTitle>
            <DialogDescription>{studentName}</DialogDescription>
          </DialogHeader>

          <div className="space-y-5 py-6">
            <div className="space-y-2">
              <Label>Оценка</Label>
              <Controller
                control={form.control}
                name="value"
                render={({ field }) => (
                  <div className="grid grid-cols-4 gap-2" role="radiogroup">
                    {GRADES.map(({ value, label }) => {
                      const active = field.value === value
                      return (
                        <button
                          key={value}
                          type="button"
                          role="radio"
                          aria-checked={active}
                          onClick={() => field.onChange(value)}
                          className={cn(
                            "flex flex-col items-center gap-0.5 rounded-xl border py-3 transition-all",
                            active ? cn("ring-2 ring-inset", gradeStyle(value)) : "hover:bg-muted",
                          )}
                        >
                          <span className="text-2xl font-semibold">{value}</span>
                          <span className="text-[11px] text-muted-foreground">{label}</span>
                        </button>
                      )
                    })}
                  </div>
                )}
              />
              {errors.value && <p className="text-xs text-destructive">{errors.value.message}</p>}
            </div>

            <FormField label="За что" htmlFor="grade-title" error={errors.title?.message}>
              <Input
                id="grade-title"
                placeholder="Лабораторная работа №1"
                {...form.register("title")}
              />
              <div className="flex flex-wrap gap-1.5">
                {TITLE_SUGGESTIONS.map((title) => (
                  <button
                    key={title}
                    type="button"
                    className="rounded-full bg-muted px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:text-foreground"
                    onClick={() => form.setValue("title", title, { shouldValidate: true })}
                  >
                    {title}
                  </button>
                ))}
              </div>
            </FormField>

            <FormField
              label="Комментарий"
              htmlFor="grade-comment"
              optional
              error={errors.comment?.message}
            >
              <Textarea id="grade-comment" rows={2} {...form.register("comment")} />
            </FormField>
          </div>

          {mutation.isError && (
            <p className="mb-4 text-sm text-destructive">{errorText(mutation.error)}</p>
          )}

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Отмена
            </Button>
            <Button type="submit" disabled={mutation.isPending}>
              {mutation.isPending && <LoaderCircle className="animate-spin" />}
              {grade ? "Сохранить" : "Поставить"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
