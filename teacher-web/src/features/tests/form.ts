import { z } from "zod"

import type { QuestionIn, TestCreateBody, TestOut } from "./api"

/** Схема формы редактора. В форме числа хранятся строками (из <input>), тип ответов — текстом. */
export const questionSchema = z
  .object({
    type: z.enum(["single", "multiple", "text", "number"]),
    text: z.string().trim().min(1, "Введите текст вопроса").max(5000),
    points: z.number("Баллы — число").int().min(1).max(100),
    options: z.array(z.object({ text: z.string(), is_correct: z.boolean() })),
    accepted_text: z.string(),
    number_value: z.string(),
    tolerance: z.string(),
    tolerance_mode: z.enum(["abs", "percent"]),
  })
  .superRefine((q, ctx) => {
    if (q.type === "single" || q.type === "multiple") {
      const filled = q.options.filter((o) => o.text.trim())
      if (filled.length < 2) {
        ctx.addIssue({ code: "custom", message: "Нужно минимум два заполненных варианта" })
      }
      const correct = filled.filter((o) => o.is_correct).length
      if (correct === 0) {
        ctx.addIssue({ code: "custom", message: "Отметьте хотя бы один правильный вариант" })
      }
      if (q.type === "single" && correct > 1) {
        ctx.addIssue({ code: "custom", message: "Для одиночного выбора правильный вариант один" })
      }
    } else if (q.type === "text") {
      if (!q.accepted_text.split("\n").some((line) => line.trim())) {
        ctx.addIssue({ code: "custom", message: "Укажите хотя бы один принимаемый ответ" })
      }
    } else if (q.type === "number") {
      if (q.number_value.trim() === "" || Number.isNaN(Number(q.number_value.replace(",", ".")))) {
        ctx.addIssue({ code: "custom", message: "Укажите корректное эталонное значение" })
      }
    }
  })

/** «Обычный тест, не допуск»: у Select не бывает пустого значения. */
export const NO_LAB = "none"

export const testSchema = z.object({
  title: z.string().trim().min(1, "Введите название теста").max(200),
  description: z.string().trim().max(5000),
  time_limit_min: z.number("Укажите время").int().min(1, "Не меньше 1 минуты").max(1440),
  shuffle_questions: z.boolean(),
  shuffle_options: z.boolean(),
  show_result_to_student: z.boolean(),
  five: z.number().int().min(1).max(100),
  four: z.number().int().min(1).max(100),
  three: z.number().int().min(1).max(100),
  /** Тест-допуск к практическому занятию: ключ занятия или "none". */
  lab_key: z.string(),
  questions: z.array(questionSchema).min(1, "Добавьте хотя бы один вопрос"),
})

export type TestFormValues = z.infer<typeof testSchema>
export type QuestionFormValues = z.infer<typeof questionSchema>

export function emptyQuestion(type: QuestionFormValues["type"] = "single"): QuestionFormValues {
  return {
    type,
    text: "",
    points: 1,
    options:
      type === "single" || type === "multiple"
        ? [
            { text: "", is_correct: true },
            { text: "", is_correct: false },
          ]
        : [],
    accepted_text: "",
    number_value: "",
    tolerance: "",
    tolerance_mode: "abs",
  }
}

export function defaultValues(): TestFormValues {
  return {
    title: "",
    description: "",
    time_limit_min: 30,
    shuffle_questions: true,
    shuffle_options: true,
    show_result_to_student: true,
    five: 90,
    four: 75,
    three: 60,
    lab_key: NO_LAB,
    questions: [emptyQuestion()],
  }
}

/** Загруженный тест → значения формы. */
export function fromTest(test: TestOut): TestFormValues {
  return {
    title: test.title,
    description: test.description ?? "",
    time_limit_min: Math.round(test.time_limit_sec / 60),
    shuffle_questions: test.shuffle_questions,
    shuffle_options: test.shuffle_options,
    show_result_to_student: test.show_result_to_student,
    five: test.thresholds?.five ?? 90,
    four: test.thresholds?.four ?? 75,
    three: test.thresholds?.three ?? 60,
    lab_key: test.lab_key ?? NO_LAB,
    questions: test.questions.map((q) => ({
      type: q.type,
      text: q.text,
      points: q.points,
      options: q.options.map((o) => ({ text: o.text, is_correct: o.is_correct })),
      accepted_text: (q.accepted_answers ?? []).join("\n"),
      number_value: q.number_value != null ? String(q.number_value) : "",
      tolerance: q.tolerance != null ? String(q.tolerance) : "",
      tolerance_mode: q.tolerance_mode,
    })),
  }
}

function toQuestionIn(q: QuestionFormValues): QuestionIn {
  const base = {
    type: q.type,
    text: q.text.trim(),
    points: q.points,
    tolerance_mode: "abs" as const,
  }
  if (q.type === "single" || q.type === "multiple") {
    return {
      ...base,
      options: q.options
        .filter((o) => o.text.trim())
        .map((o) => ({ text: o.text.trim(), is_correct: o.is_correct })),
    }
  }
  if (q.type === "text") {
    return {
      ...base,
      accepted_answers: q.accepted_text
        .split("\n")
        .map((line) => line.trim())
        .filter(Boolean),
    }
  }
  return {
    ...base,
    number_value: Number(q.number_value.replace(",", ".")),
    tolerance: q.tolerance.trim() ? Number(q.tolerance.replace(",", ".")) : 0,
    tolerance_mode: q.tolerance_mode,
  }
}

/** Значения формы → тело запроса API. */
export function toPayload(values: TestFormValues): TestCreateBody {
  return {
    title: values.title.trim(),
    description: values.description.trim() || null,
    time_limit_sec: values.time_limit_min * 60,
    shuffle_questions: values.shuffle_questions,
    shuffle_options: values.shuffle_options,
    show_result_to_student: values.show_result_to_student,
    thresholds: { five: values.five, four: values.four, three: values.three },
    lab_key: values.lab_key === NO_LAB ? null : (values.lab_key as TestOut["lab_key"]),
    questions: values.questions.map(toQuestionIn),
  }
}
