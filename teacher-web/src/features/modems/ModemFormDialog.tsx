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

import { useCheckModem, useCreateModem, useUpdateModem, type Modem } from "./api"

const schema = z.object({
  title: z.string().trim().min(1, "Введите название").max(60, "Не длиннее 60 символов"),
  address: z.string().trim().min(1, "Введите адрес модема").max(255, "Слишком длинный адрес"),
})

type FormValues = z.infer<typeof schema>

type ModemFormDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Если передан — диалог изменения. */
  modem?: Modem
  /** Название для нового модема, например «Стол 3». */
  suggestedTitle?: string
}

export function ModemFormDialog({
  open,
  onOpenChange,
  modem,
  suggestedTitle,
}: ModemFormDialogProps) {
  const create = useCreateModem()
  const update = useUpdateModem()
  const check = useCheckModem()
  const mutation = modem ? update : create
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { title: "", address: "" },
  })

  const resetCreate = create.reset
  const resetUpdate = update.reset
  useEffect(() => {
    if (!open) return
    form.reset({ title: modem?.title ?? suggestedTitle ?? "", address: modem?.address ?? "" })
    resetCreate()
    resetUpdate()
  }, [open, modem, suggestedTitle, form, resetCreate, resetUpdate])

  const onSubmit = form.handleSubmit((values) => {
    if (modem) {
      update.mutate(
        { modemId: modem.id, body: { ...values, forget_serial: false } },
        {
          onSuccess: (saved) => {
            toast.success("Модем сохранён")
            onOpenChange(false)
            check.mutate(saved.id)
          },
        },
      )
    } else {
      create.mutate(values, {
        onSuccess: (created) => {
          toast.success(`${created.title} добавлен, проверяем связь…`)
          onOpenChange(false)
          // Сразу опрашиваем модем, чтобы не ждать фонового опроса.
          check.mutate(created.id)
        },
      })
    }
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <form onSubmit={onSubmit} noValidate>
          <DialogHeader>
            <DialogTitle>{modem ? "Изменить модем" : "Новый модем"}</DialogTitle>
            <DialogDescription>
              Сервер Heimdall сам открывает веб-интерфейс модема и читает состояние. Модем должен
              быть в одной сети с компьютером преподавателя.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-6">
            <FormField
              label="Название"
              htmlFor="modem-title"
              hint="Как модем подписан в аудитории"
              error={form.formState.errors.title?.message}
            >
              <Input id="modem-title" placeholder="Стол 1" autoFocus {...form.register("title")} />
            </FormField>
            <FormField
              label="Адрес веб-интерфейса"
              htmlFor="modem-address"
              hint="IP-адрес, при необходимости с портом: 10.0.1.191 или 127.0.0.1:18101"
              error={
                form.formState.errors.address?.message ??
                (mutation.isError ? errorText(mutation.error) : undefined)
              }
            >
              <Input
                id="modem-address"
                placeholder="10.0.1.191"
                inputMode="url"
                autoComplete="off"
                spellCheck={false}
                {...form.register("address")}
              />
            </FormField>
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Отмена
            </Button>
            <Button type="submit" disabled={mutation.isPending}>
              {mutation.isPending && <LoaderCircle className="animate-spin" />}
              {modem ? "Сохранить" : "Добавить модем"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
