import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query"

import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import type { DisciplineKey } from "@/features/disciplines/disciplines"
import { api, unwrap, type Schemas } from "@/lib/api/client"

export type TestListItem = Schemas["TestListItem"]
export type TestOut = Schemas["TestOut"]
export type TestCreate = Schemas["TestCreateIn"]
/** Тело создания: дисциплину можно не указывать, тогда берётся текущая дисциплина режима. */
export type TestCreateBody = Omit<TestCreate, "discipline" | "status"> & {
  discipline?: TestCreate["discipline"]
  status?: TestCreate["status"]
}
export type QuestionOut = Schemas["QuestionOut"]
export type QuestionIn = Schemas["QuestionIn"]
export type OptionIn = Schemas["OptionIn"]
export type TestSessionOut = Schemas["TestSessionOut"]
export type TestSessionMonitor = Schemas["TestSessionMonitor"]
export type AttemptBrief = Schemas["AttemptBrief"]

export const testKeys = {
  all: ["tests"] as const,
  detail: (id: number) => ["tests", id] as const,
  list: (discipline: DisciplineKey) => ["tests", "list", discipline] as const,
  sessions: ["tests", "sessions"] as const,
  sessionList: (discipline: DisciplineKey) => ["tests", "sessions", "list", discipline] as const,
  monitor: (id: number) => ["tests", "sessions", id] as const,
}

function invalidateTests(queryClient: QueryClient) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: testKeys.all }),
    queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
  ])
}

export function useTests() {
  const { discipline } = useDiscipline()
  return useQuery({
    queryKey: testKeys.list(discipline),
    queryFn: () => unwrap(api.GET("/api/tests", { params: { query: { discipline } } })),
  })
}

export function useTest(testId: number | undefined) {
  return useQuery({
    queryKey: testId ? testKeys.detail(testId) : ["tests", "new"],
    queryFn: () =>
      unwrap(api.GET("/api/tests/{test_id}", { params: { path: { test_id: testId! } } })),
    enabled: testId !== undefined,
  })
}

/** Новый тест создаётся в текущей дисциплине режима, если редактор не указал другую. */
export function useCreateTest() {
  const queryClient = useQueryClient()
  const { discipline } = useDiscipline()
  return useMutation({
    mutationFn: (body: TestCreateBody) =>
      unwrap(
        api.POST("/api/tests", {
          body: {
            ...body,
            discipline: body.discipline ?? discipline,
            status: body.status ?? "draft",
          },
        }),
      ),
    onSuccess: () => invalidateTests(queryClient),
  })
}

export function useUpdateTest(testId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas["TestUpdate"]) =>
      unwrap(api.PUT("/api/tests/{test_id}", { params: { path: { test_id: testId } }, body })),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: testKeys.detail(testId) })
      return invalidateTests(queryClient)
    },
  })
}

export function useDeleteTest() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (testId: number) =>
      unwrap(api.DELETE("/api/tests/{test_id}", { params: { path: { test_id: testId } } })),
    onSuccess: () => {
      void invalidateTests(queryClient)
    },
  })
}

/** Загрузка из JSON-файла: тесты без дисциплины попадают в текущую дисциплину режима. */
export function useImportTests() {
  const queryClient = useQueryClient()
  const { discipline } = useDiscipline()
  return useMutation({
    mutationFn: (file: File) =>
      unwrap(
        api.POST("/api/tests/import", {
          params: { query: { discipline } },
          // openapi-fetch не умеет сам собирать multipart — передаём FormData как есть.
          body: { file: file as unknown as string },
          bodySerializer: () => {
            const form = new FormData()
            form.append("file", file)
            return form
          },
        }),
      ),
    onSuccess: () => invalidateTests(queryClient),
  })
}

/** Опубликовать или снять с публикации: шлём тест целиком с новым статусом. */
export function useSetTestStatus() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ test, status }: { test: TestOut; status: TestOut["status"] }) =>
      unwrap(
        api.PUT("/api/tests/{test_id}", {
          params: { path: { test_id: test.id } },
          body: {
            title: test.title,
            description: test.description,
            time_limit_sec: test.time_limit_sec,
            shuffle_questions: test.shuffle_questions,
            shuffle_options: test.shuffle_options,
            questions_per_attempt: test.questions_per_attempt,
            show_result_to_student: test.show_result_to_student,
            thresholds: test.thresholds,
            status,
            questions: test.questions.map(stripQuestion),
          },
        }),
      ),
    onSuccess: () => invalidateTests(queryClient),
  })
}

/** QuestionOut → QuestionIn: убираем серверные id, оставляем то, что принимает API. */
export function stripQuestion(q: QuestionOut): QuestionIn {
  return {
    type: q.type,
    text: q.text,
    points: q.points,
    options: q.options.map((o) => ({ text: o.text, is_correct: o.is_correct })),
    accepted_answers: q.accepted_answers ?? [],
    number_value: q.number_value,
    tolerance: q.tolerance,
    tolerance_mode: q.tolerance_mode,
  }
}

// --- Запуски и монитор ---

export function useTestSessions() {
  const { discipline } = useDiscipline()
  return useQuery({
    queryKey: testKeys.sessionList(discipline),
    queryFn: () =>
      unwrap(api.GET("/api/tests/sessions/list", { params: { query: { discipline } } })),
  })
}

export function useLaunchSession() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas["TestSessionCreate"]) =>
      unwrap(api.POST("/api/tests/sessions", { body })),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: testKeys.sessions })
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] })
    },
  })
}

/** Монитор запуска с автообновлением раз в 2 секунды, пока запуск открыт. */
export function useMonitor(sessionId: number) {
  return useQuery({
    queryKey: testKeys.monitor(sessionId),
    queryFn: () =>
      unwrap(
        api.GET("/api/tests/sessions/{session_id}", {
          params: { path: { session_id: sessionId } },
        }),
      ),
    refetchInterval: (query) => (query.state.data?.status === "open" ? 2000 : false),
  })
}

export function useCloseSession() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (sessionId: number) =>
      unwrap(
        api.POST("/api/tests/sessions/{session_id}/close", {
          params: { path: { session_id: sessionId } },
        }),
      ),
    onSuccess: (_data, sessionId) => {
      void queryClient.invalidateQueries({ queryKey: testKeys.monitor(sessionId) })
      void queryClient.invalidateQueries({ queryKey: testKeys.sessions })
    },
  })
}

function useAttemptAction(action: "continue" | "finish") {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ attemptId }: { attemptId: number; sessionId: number }) =>
      unwrap(
        api.POST(
          `/api/tests/attempts/{attempt_id}/${action}` as "/api/tests/attempts/{attempt_id}/continue",
          {
            params: { path: { attempt_id: attemptId } },
          },
        ),
      ),
    onSuccess: (_data, { sessionId }) =>
      queryClient.invalidateQueries({ queryKey: testKeys.monitor(sessionId) }),
  })
}

export const useContinueAttempt = () => useAttemptAction("continue")
export const useFinishAttempt = () => useAttemptAction("finish")

export function useAddTime() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      attemptId,
      seconds,
    }: {
      attemptId: number
      seconds: number
      sessionId: number
    }) =>
      unwrap(
        api.POST("/api/tests/attempts/{attempt_id}/add-time", {
          params: { path: { attempt_id: attemptId } },
          body: { seconds },
        }),
      ),
    onSuccess: (_data, { sessionId }) =>
      queryClient.invalidateQueries({ queryKey: testKeys.monitor(sessionId) }),
  })
}
