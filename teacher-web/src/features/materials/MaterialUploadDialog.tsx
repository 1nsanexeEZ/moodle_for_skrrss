import { zodResolver } from "@hookform/resolvers/zod"
import { FileUp, LoaderCircle } from "lucide-react"
import { useRef, useState } from "react"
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
import { Textarea } from "@/components/ui/textarea"
import { DISCIPLINES, type DisciplineKey } from "@/features/disciplines/disciplines"
import { errorText } from "@/lib/api/client"

import { useUploadMaterial } from "./api"
import { LabSelect } from "./LabSelect"
import {
  formatFileSize,
  MATERIAL_ACCEPT,
  MATERIAL_EXTENSIONS,
  materialFileProblem,
  titleFromFilename,
} from "./materialFiles"

const schema = z.object({
  title: z.string().trim().min(1, "Введите название").max(200, "Не длиннее 200 символов"),
  description: z.string().trim().max(2000, "Не длиннее 2000 символов"),
})

type FormValues = z.infer<typeof schema>

type MaterialUploadDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  discipline: DisciplineKey
}

export function MaterialUploadDialog({
  open,
  onOpenChange,
  discipline,
}: MaterialUploadDialogProps) {
  // Содержимое диалога размонтируется при закрытии, поэтому каждое открытие начинается с чистого листа.
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <MaterialUploadForm discipline={discipline} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  )
}

function MaterialUploadForm({
  discipline,
  onDone,
}: {
  discipline: DisciplineKey
  onDone: () => void
}) {
  const upload = useUploadMaterial()
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File>()
  const [fileError, setFileError] = useState<string>()
  const [labKey, setLabKey] = useState<string | null>(null)
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { title: "", description: "" },
  })

  const chooseFile = (chosen: File) => {
    setFile(chosen)
    setFileError(materialFileProblem(chosen))
    if (!form.getValues("title").trim()) {
      form.setValue("title", titleFromFilename(chosen.name))
    }
  }

  const onSubmit = form.handleSubmit((values) => {
    const problem = materialFileProblem(file)
    if (!file || problem) {
      setFileError(problem)
      return
    }
    upload.mutate(
      { file, discipline, labKey: labKey ?? undefined, ...values },
      {
        onSuccess: (created) => {
          toast.success(`Методичка «${created.title}» загружена`)
          onDone()
        },
      },
    )
  })

  return (
    <form onSubmit={onSubmit} noValidate>
      <DialogHeader>
        <DialogTitle>Новая методичка</DialogTitle>
        <DialogDescription>
          Файл появится у обучающихся в приложении в разделе дисциплины{" "}
          {DISCIPLINES[discipline].title}. Если выбрать рабочее место, обучающийся увидит методичку
          прямо в задании этого РМ.
        </DialogDescription>
      </DialogHeader>
      <div className="space-y-4 py-6">
        <FormField
          label="Файл"
          htmlFor="material-file"
          hint={`${MATERIAL_EXTENSIONS.join(", ")} — до 50 МБ`}
          error={fileError}
        >
          <input
            ref={input}
            id="material-file"
            type="file"
            accept={MATERIAL_ACCEPT}
            className="hidden"
            onChange={(event) => {
              const chosen = event.target.files?.[0]
              if (chosen) chooseFile(chosen)
              event.target.value = ""
            }}
          />
          <Button
            type="button"
            variant="outline"
            className="w-full justify-start"
            onClick={() => input.current?.click()}
          >
            <FileUp />
            <span className="truncate">
              {file ? `${file.name} · ${formatFileSize(file.size)}` : "Выбрать файл…"}
            </span>
          </Button>
        </FormField>
        <FormField
          label="Название"
          htmlFor="material-title"
          error={form.formState.errors.title?.message}
        >
          <Input id="material-title" {...form.register("title")} />
        </FormField>
        <FormField
          label="Рабочее место"
          htmlFor="material-lab"
          hint="Методичка по РМ откроется у обучающегося кнопкой в задании"
        >
          <LabSelect id="material-lab" value={labKey} onChange={setLabKey} className="w-full" />
        </FormField>
        <FormField
          label="Описание"
          htmlFor="material-description"
          optional
          error={
            form.formState.errors.description?.message ??
            (upload.isError ? errorText(upload.error) : undefined)
          }
        >
          <Textarea id="material-description" rows={3} {...form.register("description")} />
        </FormField>
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onDone}>
          Отмена
        </Button>
        <Button type="submit" disabled={upload.isPending}>
          {upload.isPending && <LoaderCircle className="animate-spin" />}
          Загрузить
        </Button>
      </DialogFooter>
    </form>
  )
}
