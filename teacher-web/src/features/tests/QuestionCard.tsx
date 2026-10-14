import { GripVertical, Plus, Trash2 } from "lucide-react"
import {
  Controller,
  useFieldArray,
  useWatch,
  type Control,
  type UseFormRegister,
} from "react-hook-form"

import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"
import { cn } from "@/lib/utils"

import type { TestFormValues } from "./form"
import { QUESTION_TYPE_LABELS, type QuestionType } from "./shared"

const TYPES: QuestionType[] = ["single", "multiple", "text", "number"]

type QuestionCardProps = {
  index: number
  control: Control<TestFormValues>
  register: UseFormRegister<TestFormValues>
  error?: string
  onTypeChange: (type: QuestionType) => void
  onRemove: () => void
  dragHandleProps?: Record<string, unknown>
}

export function QuestionCard({
  index,
  control,
  register,
  error,
  onTypeChange,
  onRemove,
  dragHandleProps,
}: QuestionCardProps) {
  const options = useFieldArray({ control, name: `questions.${index}.options` })
  const type = useWatch({ control, name: `questions.${index}.type` })

  return (
    <div className="rounded-2xl border bg-card p-4 shadow-xs sm:p-5">
      <div className="flex items-start gap-2">
        <button
          type="button"
          className="mt-1.5 cursor-grab text-muted-foreground active:cursor-grabbing"
          aria-label="Перетащить вопрос"
          {...dragHandleProps}
        >
          <GripVertical className="size-5" />
        </button>
        <div className="flex-1 space-y-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-semibold text-muted-foreground">Вопрос {index + 1}</span>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              onClick={onRemove}
              aria-label="Удалить вопрос"
            >
              <Trash2 />
            </Button>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {TYPES.map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => onTypeChange(t)}
                className={cn(
                  "rounded-full border px-3 py-1 text-xs font-medium transition-colors",
                  t === type
                    ? "border-primary bg-primary/10 text-primary"
                    : "text-muted-foreground hover:bg-muted",
                )}
              >
                {QUESTION_TYPE_LABELS[t]}
              </button>
            ))}
          </div>

          <Textarea rows={2} placeholder="Текст вопроса" {...register(`questions.${index}.text`)} />

          {(type === "single" || type === "multiple") && (
            <div className="space-y-2">
              <Label className="text-xs text-muted-foreground">
                Варианты ответа {type === "single" ? "(один верный)" : "(можно несколько верных)"}
              </Label>
              {options.fields.map((field, oi) => (
                <div key={field.id} className="flex items-center gap-2">
                  <Controller
                    control={control}
                    name={`questions.${index}.options.${oi}.is_correct`}
                    render={({ field: cb }) => (
                      <Checkbox
                        checked={cb.value}
                        onCheckedChange={(v) => cb.onChange(v === true)}
                        aria-label="Правильный вариант"
                      />
                    )}
                  />
                  <Input
                    className="flex-1"
                    placeholder={`Вариант ${oi + 1}`}
                    {...register(`questions.${index}.options.${oi}.text`)}
                  />
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    disabled={options.fields.length <= 2}
                    onClick={() => options.remove(oi)}
                    aria-label="Убрать вариант"
                  >
                    <Trash2 />
                  </Button>
                </div>
              ))}
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => options.append({ text: "", is_correct: false })}
                disabled={options.fields.length >= 12}
              >
                <Plus />
                Добавить вариант
              </Button>
            </div>
          )}

          {type === "text" && (
            <div className="space-y-2">
              <Label htmlFor={`accepted-${index}`} className="text-xs text-muted-foreground">
                Принимаемые ответы — по одному на строку (без учёта регистра и лишних пробелов)
              </Label>
              <Textarea
                id={`accepted-${index}`}
                rows={3}
                placeholder={"Хеймдалль\nHeimdall"}
                {...register(`questions.${index}.accepted_text`)}
              />
            </div>
          )}

          {type === "number" && (
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor={`num-${index}`} className="text-xs text-muted-foreground">
                  Эталон
                </Label>
                <Input
                  id={`num-${index}`}
                  type="number"
                  step="any"
                  placeholder="14.1"
                  {...register(`questions.${index}.number_value`)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor={`tol-${index}`} className="text-xs text-muted-foreground">
                  Допуск
                </Label>
                <Input
                  id={`tol-${index}`}
                  type="number"
                  step="any"
                  placeholder="0.5"
                  {...register(`questions.${index}.tolerance`)}
                />
              </div>
              <div className="space-y-1.5">
                <Label className="text-xs text-muted-foreground">Тип допуска</Label>
                <Controller
                  control={control}
                  name={`questions.${index}.tolerance_mode`}
                  render={({ field }) => (
                    <div className="flex rounded-lg border p-0.5">
                      {(["abs", "percent"] as const).map((mode) => (
                        <button
                          key={mode}
                          type="button"
                          onClick={() => field.onChange(mode)}
                          className={cn(
                            "flex-1 rounded-md py-1.5 text-xs font-medium transition-colors",
                            field.value === mode
                              ? "bg-primary text-primary-foreground"
                              : "text-muted-foreground",
                          )}
                        >
                          {mode === "abs" ? "± ед." : "± %"}
                        </button>
                      ))}
                    </div>
                  )}
                />
              </div>
            </div>
          )}

          <div className="flex items-center gap-2">
            <Label htmlFor={`points-${index}`} className="text-xs text-muted-foreground">
              Баллов за вопрос
            </Label>
            <Input
              id={`points-${index}`}
              type="number"
              min={1}
              max={100}
              className="w-20"
              {...register(`questions.${index}.points`, { valueAsNumber: true })}
            />
          </div>

          {error && <p className="text-xs text-destructive">{error}</p>}
        </div>
      </div>
    </div>
  )
}
