import { zodResolver } from "@hookform/resolvers/zod"
import { LoaderCircle, Plus, RefreshCw, Rocket, Save } from "lucide-react"
import { Controller, useFieldArray, useForm, useWatch } from "react-hook-form"
import { useNavigate, useParams } from "react-router"
import { toast } from "sonner"

import { EmptyState } from "@/components/EmptyState"
import { FormField } from "@/components/FormField"
import { InlineLoader } from "@/components/StatusScreens"
import { PageHeader } from "@/components/PageHeader"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { useLabCatalog } from "@/features/labs/api"
import { errorText } from "@/lib/api/client"

import { useCreateTest, useTest, useUpdateTest } from "./api"
import {
  defaultValues,
  emptyQuestion,
  NO_LAB,
  fromTest,
  testSchema,
  toPayload,
  type TestFormValues,
} from "./form"
import { QuestionCard } from "./QuestionCard"
import type { QuestionType } from "./shared"

function EditorForm({ testId, initial }: { testId?: number; initial: TestFormValues }) {
  const navigate = useNavigate()
  const create = useCreateTest()
  const update = useUpdateTest(testId ?? 0)

  const form = useForm<TestFormValues>({
    resolver: zodResolver(testSchema),
    defaultValues: initial,
  })
  const questions = useFieldArray({ control: form.control, name: "questions" })
  const { errors } = form.formState
  const behavior = useWatch({ control: form.control })
  const { data: labs } = useLabCatalog()

  const submit = (publish: boolean) =>
    form.handleSubmit(
      (values) => {
        const payload = toPayload(values)
        if (testId) {
          update.mutate(
            { ...payload, status: publish ? "published" : undefined },
            {
              onSuccess: () => {
                toast.success(publish ? "Тест сохранён и опубликован" : "Тест сохранён")
                navigate("/tests")
              },
              onError: (error) => toast.error(errorText(error)),
            },
          )
        } else {
          create.mutate(payload, {
            onSuccess: (test) => {
              toast.success("Тест создан")
              navigate(publish ? `/tests/${test.id}` : "/tests")
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      },
      () => toast.error("Проверьте заполнение вопросов"),
    )

  const pending = create.isPending || update.isPending

  return (
    <form>
      <PageHeader
        back={{ to: "/tests", label: "К тестам" }}
        title={testId ? "Редактирование теста" : "Новый тест"}
        description="Проверку и оценку 2–5 считает сервер. Студент не видит правильные ответы."
        actions={
          <div className="flex gap-2">
            <Button type="button" variant="outline" disabled={pending} onClick={submit(false)}>
              {pending ? <LoaderCircle className="animate-spin" /> : <Save />}
              Сохранить черновик
            </Button>
            <Button type="button" disabled={pending} onClick={submit(true)}>
              <Rocket />
              {testId ? "Сохранить и опубликовать" : "Создать и опубликовать"}
            </Button>
          </div>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <div className="space-y-4 lg:order-1">
          {questions.fields.map((field, index) => (
            <QuestionCard
              key={field.id}
              index={index}
              control={form.control}
              register={form.register}
              error={errors.questions?.[index]?.message ?? errors.questions?.[index]?.text?.message}
              onTypeChange={(type: QuestionType) => {
                form.setValue(`questions.${index}.type`, type)
                if (
                  (type === "single" || type === "multiple") &&
                  form.getValues(`questions.${index}.options`).length < 2
                ) {
                  form.setValue(`questions.${index}.options`, [
                    { text: "", is_correct: true },
                    { text: "", is_correct: false },
                  ])
                }
              }}
              onRemove={() => questions.remove(index)}
            />
          ))}
          {typeof errors.questions?.message === "string" && (
            <p className="text-sm text-destructive">{errors.questions.message}</p>
          )}
          <Button
            type="button"
            variant="outline"
            className="w-full border-dashed"
            onClick={() => questions.append(emptyQuestion())}
          >
            <Plus />
            Добавить вопрос
          </Button>
        </div>

        <aside className="space-y-5 lg:order-2">
          <div className="space-y-4 rounded-2xl border bg-card p-5 shadow-xs">
            <FormField label="Название" htmlFor="test-title" error={errors.title?.message}>
              <Input id="test-title" placeholder="Основы радиосвязи" {...form.register("title")} />
            </FormField>
            <FormField label="Описание" htmlFor="test-desc" optional>
              <Textarea id="test-desc" rows={2} {...form.register("description")} />
            </FormField>
            <FormField
              label="Время, минут"
              htmlFor="test-time"
              error={errors.time_limit_min?.message}
            >
              <Input
                id="test-time"
                type="number"
                min={1}
                max={1440}
                {...form.register("time_limit_min", { valueAsNumber: true })}
              />
            </FormField>
            <FormField label="Тест-допуск к практическому занятию" htmlFor="test-lab">
              <Controller
                control={form.control}
                name="lab_key"
                render={({ field }) => (
                  <Select value={field.value} onValueChange={field.onChange}>
                    <SelectTrigger id="test-lab" className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value={NO_LAB}>Нет — обычный тест</SelectItem>
                      {labs?.map((lab) => (
                        <SelectItem key={lab.key} value={lab.key}>
                          {lab.title}
                        </SelectItem>
                      ))}
                      {field.value !== NO_LAB && !labs?.some((lab) => lab.key === field.value) && (
                        <SelectItem value={field.value}>{field.value}</SelectItem>
                      )}
                    </SelectContent>
                  </Select>
                )}
              />
              <p className="text-xs text-muted-foreground">
                Без оценки 3 и выше за этот тест студента не назначить на занятие.
              </p>
            </FormField>
          </div>

          <div className="space-y-3 rounded-2xl border bg-card p-5 shadow-xs">
            <h3 className="text-sm font-semibold">Пороги оценок, %</h3>
            <div className="grid grid-cols-3 gap-2">
              {(["five", "four", "three"] as const).map((key, i) => (
                <div key={key} className="space-y-1">
                  <Label className="text-xs text-muted-foreground">Оценка {5 - i}</Label>
                  <Input
                    type="number"
                    min={1}
                    max={100}
                    {...form.register(key, { valueAsNumber: true })}
                  />
                </div>
              ))}
            </div>
            <p className="text-xs text-muted-foreground">Должно убывать: 5 &gt; 4 &gt; 3.</p>
          </div>

          <div className="space-y-3 rounded-2xl border bg-card p-5 shadow-xs">
            <h3 className="text-sm font-semibold">Поведение</h3>
            {(
              [
                ["shuffle_questions", "Перемешивать вопросы"],
                ["shuffle_options", "Перемешивать варианты"],
                ["show_result_to_student", "Показывать результат студенту"],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="flex cursor-pointer items-center gap-2.5 text-sm">
                <Checkbox
                  checked={behavior[key] ?? false}
                  onCheckedChange={(v) => form.setValue(key, v === true)}
                />
                {label}
              </label>
            ))}
          </div>
        </aside>
      </div>
    </form>
  )
}

export function TestEditorPage() {
  const params = useParams()
  // Маршрут /tests/new не задаёт :testId, поэтому новый тест — это и «new», и отсутствие параметра.
  const isNew = !params.testId || params.testId === "new" || Number.isNaN(Number(params.testId))
  const testId = isNew ? undefined : Number(params.testId)
  const query = useTest(testId)

  if (isNew) return <EditorForm key="new" initial={defaultValues()} />
  if (query.isPending) return <InlineLoader />
  if (query.isError || !query.data) {
    return (
      <EmptyState
        icon={RefreshCw}
        title="Не удалось загрузить тест"
        description="Проверьте связь с сервером и попробуйте ещё раз."
        actions={
          <Button onClick={() => query.refetch()}>
            <RefreshCw />
            Повторить
          </Button>
        }
      />
    )
  }

  return <EditorForm key={testId} testId={testId} initial={fromTest(query.data)} />
}
