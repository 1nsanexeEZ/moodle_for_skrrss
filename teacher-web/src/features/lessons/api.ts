import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query"

import { invalidateRoster } from "@/features/groups/api"
import { labKeys } from "@/features/labs/api"
import { testKeys } from "@/features/tests/api"
import { api, unwrap, type Schemas } from "@/lib/api/client"

export type Lesson = Schemas["LessonOut"]
export type LessonBrief = Schemas["LessonBrief"]
export type LessonCreate = Schemas["LessonCreate"]
export type LessonUpdate = Schemas["LessonUpdate"]
export type LessonRound = Schemas["LessonRoundOut"]
export type LessonRoundRm = Schemas["LessonRoundRmOut"]
export type LessonSeat = Schemas["LessonSeatOut"]
/** Рассадка смены: lab_key → обучающиеся по порядку. */
export type Seating = Record<string, number[]>

export const lessonKeys = {
  all: ["lessons"] as const,
  list: ["lessons", "list"] as const,
  detail: (id: number) => ["lessons", "detail", id] as const,
}

/** Тесты и запуски РМ практического занятия видны и в своих разделах: их списки тоже сбрасываем. */
function invalidateAround(queryClient: QueryClient) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: lessonKeys.all }),
    queryClient.invalidateQueries({ queryKey: labKeys.launches }),
    queryClient.invalidateQueries({ queryKey: testKeys.sessions }),
    queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
  ])
}

export function useLessons() {
  return useQuery({
    queryKey: lessonKeys.list,
    queryFn: () => unwrap(api.GET("/api/lessons")),
  })
}

export function lessonQuery(lessonId: number) {
  return {
    queryKey: lessonKeys.detail(lessonId),
    queryFn: () =>
      unwrap(api.GET("/api/lessons/{lesson_id}", { params: { path: { lesson_id: lessonId } } })),
  }
}

/** Практическое занятие; пока идёт — опрос раз в 3 с: оценки за тесты приходят сами. */
export function useLesson(lessonId: number | undefined) {
  return useQuery({
    ...lessonQuery(lessonId ?? 0),
    enabled: lessonId !== undefined && lessonId > 0,
    refetchInterval: (query) => (query.state.data?.status === "active" ? 3000 : false),
  })
}

function useLessonMutation<Vars>(request: (vars: Vars) => Promise<Lesson>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: request,
    onSuccess: (lesson) => {
      queryClient.setQueryData(lessonKeys.detail(lesson.id), lesson)
      void invalidateAround(queryClient)
    },
  })
}

export function useCreateLesson() {
  return useLessonMutation((body: LessonCreate) => unwrap(api.POST("/api/lessons", { body })))
}

export function useUpdateLesson(lessonId: number) {
  return useLessonMutation((body: LessonUpdate) =>
    unwrap(
      api.PATCH("/api/lessons/{lesson_id}", { params: { path: { lesson_id: lessonId } }, body }),
    ),
  )
}

export function useStartLessonTests(lessonId: number) {
  return useLessonMutation((labKeys: string[]) =>
    unwrap(
      api.POST("/api/lessons/{lesson_id}/tests", {
        params: { path: { lesson_id: lessonId } },
        body: { lab_keys: labKeys as Schemas["LessonTestsIn"]["lab_keys"] },
      }),
    ),
  )
}

export function useNextRound(lessonId: number) {
  return useLessonMutation(() =>
    unwrap(
      api.POST("/api/lessons/{lesson_id}/rotate", { params: { path: { lesson_id: lessonId } } }),
    ),
  )
}

export function useCloseLesson(lessonId: number) {
  return useLessonMutation(() =>
    unwrap(
      api.POST("/api/lessons/{lesson_id}/close", { params: { path: { lesson_id: lessonId } } }),
    ),
  )
}

export function useDeleteLesson() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (lessonId: number) =>
      unwrap(api.DELETE("/api/lessons/{lesson_id}", { params: { path: { lesson_id: lessonId } } })),
    onSuccess: () => void invalidateAround(queryClient),
  })
}

/** Оценка за РМ одному обучающемуся прямо из практического занятия: та же ручка, что и на странице запуска. */
export function useGradeLessonRm(lessonId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({
      launchId,
      studentId,
      value,
    }: {
      launchId: number
      studentId: number
      value: number
    }) =>
      unwrap(
        api.POST("/api/labs/launches/{launch_id}/grades", {
          params: { path: { launch_id: launchId } },
          body: { grades: [{ student_id: studentId, value }] },
        }),
      ),
    onSuccess: (launch) => {
      queryClient.setQueryData(labKeys.monitor(launch.id), launch)
      void queryClient.invalidateQueries({ queryKey: lessonKeys.detail(lessonId) })
      void invalidateRoster(queryClient)
    },
  })
}

/** Сколько обучающихся на РМ практического занятия, по порядку: 6 на 3 РМ — по двое, лишние — на первые РМ. */
export function evenSeating(labKeys: string[], studentIds: number[]): Seating {
  const seating: Seating = {}
  const perRm = Math.floor(studentIds.length / labKeys.length)
  const extra = studentIds.length % labKeys.length
  let start = 0
  labKeys.forEach((key, index) => {
    const size = perRm + (index < extra ? 1 : 0)
    seating[key] = studentIds.slice(start, start + size)
    start += size
  })
  return seating
}

/** «РМ № 1. Точка-точка» → «РМ № 1». */
export function shortTitle(title: string): string {
  return title.split(".")[0]?.trim() || title
}
