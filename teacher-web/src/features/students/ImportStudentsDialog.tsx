import { ArrowLeft, FileSpreadsheet, LoaderCircle, TriangleAlert, UserPlus } from "lucide-react"
import { useRef, useState } from "react"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import {
  useBulkCreateStudents,
  useParseFile,
  useParseText,
  type StudentName,
} from "@/features/groups/api"
import { errorText } from "@/lib/api/client"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

const PLACEHOLDER = `1. Иванов Иван Иванович
2. Петрова Анна Сергеевна
3. Сидоров С.С.`

const STUDENT_FORMS = ["студента", "студентов", "студентов"] as const

type Parsed = { students: StudentName[]; skipped_lines: string[] }

type ImportStudentsDialogProps = {
  open: boolean
  onOpenChange: (open: boolean) => void
  groupId: number
  groupName: string
}

function FileDropZone({ onFile, pending }: { onFile: (file: File) => void; pending: boolean }) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragOver, setDragOver] = useState(false)

  return (
    <button
      type="button"
      disabled={pending}
      onClick={() => inputRef.current?.click()}
      onDragOver={(e) => {
        e.preventDefault()
        setDragOver(true)
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragOver(false)
        const file = e.dataTransfer.files[0]
        if (file) onFile(file)
      }}
      className={cn(
        "flex w-full flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed px-6 py-12 text-center transition-colors",
        dragOver ? "border-primary bg-accent" : "hover:border-primary/40 hover:bg-muted/50",
      )}
    >
      <span className="flex size-12 items-center justify-center rounded-2xl bg-accent text-accent-foreground">
        {pending ? (
          <LoaderCircle className="size-6 animate-spin" />
        ) : (
          <FileSpreadsheet className="size-6" />
        )}
      </span>
      <div>
        <div className="text-sm font-medium">Перетащите файл сюда или нажмите, чтобы выбрать</div>
        <div className="mt-1 text-xs text-muted-foreground">
          Excel (.xlsx), CSV или текстовый файл. Подойдут столбцы «ФИО» или «Фамилия / Имя /
          Отчество».
        </div>
      </div>
      <input
        ref={inputRef}
        type="file"
        accept=".xlsx,.csv,.txt"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0]
          if (file) onFile(file)
          e.target.value = ""
        }}
      />
    </button>
  )
}

export function ImportStudentsDialog({ open, onOpenChange, ...props }: ImportStudentsDialogProps) {
  // Содержимое диалога размонтируется при закрытии, поэтому каждое открытие начинается с чистого листа.
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-2xl">
        <ImportStudentsBody {...props} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  )
}

function ImportStudentsBody({
  groupId,
  groupName,
  onDone,
}: {
  groupId: number
  groupName: string
  onDone: () => void
}) {
  const [text, setText] = useState("")
  const [parsed, setParsed] = useState<Parsed>()
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const parseText = useParseText()
  const parseFile = useParseFile()
  const bulk = useBulkCreateStudents(groupId)

  function showPreview(result: Parsed) {
    if (!result.students.length) {
      toast.error("Не удалось распознать ни одного ФИО", {
        description: "Проверьте, что каждый студент записан на отдельной строке.",
      })
      return
    }
    setParsed(result)
    setSelected(new Set(result.students.map((_, i) => i)))
  }

  const onError = (error: Error) => toast.error(errorText(error))

  function submit() {
    if (!parsed) return
    const students = parsed.students.filter((_, i) => selected.has(i))
    bulk.mutate(students, {
      onSuccess: ({ created, skipped }) => {
        toast.success(`Добавлено студентов: ${created.length}`, {
          description: skipped.length
            ? `Уже были в группе и пропущены: ${skipped.length}.`
            : "Коды для входа сгенерированы автоматически.",
        })
        onDone()
      },
      onError,
    })
  }

  const allSelected = parsed && selected.size === parsed.students.length

  return (
    <>
      <DialogHeader>
        <DialogTitle>Импорт студентов в группу {groupName}</DialogTitle>
        <DialogDescription>
          {parsed
            ? "Проверьте список. Снимите галочки с тех, кого добавлять не нужно."
            : "Вставьте список ФИО или загрузите файл — система сама разберёт фамилии, имена и отчества."}
        </DialogDescription>
      </DialogHeader>

      {!parsed ? (
        <Tabs defaultValue="text" className="pt-2">
          <TabsList className="w-full">
            <TabsTrigger value="text">Вставить список</TabsTrigger>
            <TabsTrigger value="file">Загрузить файл</TabsTrigger>
          </TabsList>
          <TabsContent value="text" className="space-y-3 pt-3">
            <Textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder={PLACEHOLDER}
              className="min-h-56 font-mono text-sm"
              autoFocus
            />
            <p className="text-xs text-muted-foreground">
              По одному студенту в строке. Нумерация и инициалы распознаются автоматически.
            </p>
            <div className="flex justify-end">
              <Button
                disabled={!text.trim() || parseText.isPending}
                onClick={() => parseText.mutate(text, { onSuccess: showPreview, onError })}
              >
                {parseText.isPending && <LoaderCircle className="animate-spin" />}
                Распознать
              </Button>
            </div>
          </TabsContent>
          <TabsContent value="file" className="pt-3">
            <FileDropZone
              pending={parseFile.isPending}
              onFile={(file) => parseFile.mutate(file, { onSuccess: showPreview, onError })}
            />
          </TabsContent>
        </Tabs>
      ) : (
        <div className="space-y-3">
          <div className="max-h-80 overflow-y-auto rounded-xl border">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-muted/60 backdrop-blur">
                <tr className="text-left text-xs text-muted-foreground">
                  <th className="w-10 px-3 py-2">
                    <Checkbox
                      checked={allSelected ? true : selected.size ? "indeterminate" : false}
                      onCheckedChange={(checked) =>
                        setSelected(checked ? new Set(parsed.students.map((_, i) => i)) : new Set())
                      }
                      aria-label="Выбрать всех"
                    />
                  </th>
                  <th className="px-3 py-2 font-medium">Фамилия</th>
                  <th className="px-3 py-2 font-medium">Имя</th>
                  <th className="px-3 py-2 font-medium">Отчество</th>
                </tr>
              </thead>
              <tbody>
                {parsed.students.map((student, i) => (
                  <tr
                    key={i}
                    className={cn("border-t", !selected.has(i) && "text-muted-foreground")}
                  >
                    <td className="px-3 py-2">
                      <Checkbox
                        checked={selected.has(i)}
                        onCheckedChange={(checked) =>
                          setSelected((prev) => {
                            const next = new Set(prev)
                            if (checked) next.add(i)
                            else next.delete(i)
                            return next
                          })
                        }
                        aria-label={`Добавить ${student.last_name}`}
                      />
                    </td>
                    <td className="px-3 py-2 font-medium">{student.last_name}</td>
                    <td className="px-3 py-2">{student.first_name}</td>
                    <td className="px-3 py-2">{student.middle_name ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {parsed.skipped_lines.length > 0 && (
            <div className="rounded-xl bg-warning/10 p-3 text-sm">
              <div className="flex items-center gap-2 font-medium">
                <TriangleAlert className="size-4 text-warning" />
                Не распознаны строки ({parsed.skipped_lines.length}):
              </div>
              <ul className="mt-1.5 list-inside list-disc space-y-0.5 pl-1 text-xs text-muted-foreground">
                {parsed.skipped_lines.slice(0, 6).map((line, i) => (
                  <li key={i} className="truncate">
                    {line}
                  </li>
                ))}
                {parsed.skipped_lines.length > 6 && (
                  <li>…и ещё {parsed.skipped_lines.length - 6}</li>
                )}
              </ul>
            </div>
          )}
        </div>
      )}

      {parsed && (
        <DialogFooter className="sm:justify-between">
          <Button variant="ghost" onClick={() => setParsed(undefined)}>
            <ArrowLeft />
            Назад
          </Button>
          <Button disabled={!selected.size || bulk.isPending} onClick={submit}>
            {bulk.isPending ? <LoaderCircle className="animate-spin" /> : <UserPlus />}
            Добавить {pluralize(selected.size, STUDENT_FORMS)}
          </Button>
        </DialogFooter>
      )}
    </>
  )
}
