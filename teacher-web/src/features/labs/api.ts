import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import type { DisciplineKey } from "@/features/disciplines/disciplines"
import { invalidateRoster } from "@/features/groups/api"
import { api, unwrap, type Schemas } from "@/lib/api/client"

export type Lab = Schemas["LabCatalogEntryOut"]
export type LabStudent = Schemas["LabStudentOut"]
export type LabLaunch = Schemas["LabLaunchOut"]
export type LabLaunchCreate = Omit<Schemas["LabLaunchCreate"], "solo"> & { solo?: boolean }
export type ModemLayout = Schemas["LabModemLayoutOut"]
export type LabGrades = Schemas["LabGradesIn"]

export const labKeys = {
  catalog: (discipline: DisciplineKey) => ["labs", "catalog", discipline] as const,
  // Префикс ["labs", "launches", "list"] сбрасывает списки всех дисциплин разом.
  launches: ["labs", "launches", "list"] as const,
  launchList: (discipline: DisciplineKey) => ["labs", "launches", "list", discipline] as const,
  monitor: (id: number) => ["labs", "launches", "detail", id] as const,
  students: (groupId: number | undefined, labKey?: string, lessonId?: number) =>
    ["labs", "groups", groupId, "students", labKey ?? null, lessonId ?? null] as const,
  modemLayout: (groupId: number | undefined, labKey?: string) =>
    ["labs", "modem-layout", groupId, labKey ?? null] as const,
  modemGroups: (labKey: string) => ["labs", "modem-groups", labKey] as const,
}

export function useLabCatalog() {
  const { discipline } = useDiscipline()
  return useQuery({
    queryKey: labKeys.catalog(discipline),
    queryFn: () => unwrap(api.GET("/api/labs/catalog", { params: { query: { discipline } } })),
  })
}

/**
 * Студенты группы; с labKey — ещё и сдан ли каждым тест-допуск к занятию (admitted). С lessonId
 * допуском считается и тест этого РМ, сданный на практическом занятии.
 */
export function groupStudentsQuery(groupId: number, labKey?: string, lessonId?: number) {
  return {
    queryKey: labKeys.students(groupId, labKey, lessonId),
    queryFn: () =>
      unwrap(
        api.GET("/api/labs/groups/{group_id}/students", {
          params: {
            path: { group_id: groupId },
            query: { lab_key: labKey, lesson_id: lessonId },
          },
        }),
      ),
  }
}

export function useLabGroupStudents(
  groupId: number | undefined,
  labKey?: string,
  lessonId?: number,
) {
  return useQuery({
    ...groupStudentsQuery(groupId ?? 0, labKey, lessonId),
    enabled: groupId !== undefined,
    // Допуск дописывают, пока открыт запуск РМ: без опроса плашка «не сдан» оставалась до перезахода.
    refetchInterval: labKey ? 5000 : false,
  })
}

export function useLabLaunches() {
  const { discipline } = useDiscipline()
  return useQuery({
    queryKey: labKeys.launchList(discipline),
    queryFn: (): Promise<LabLaunch[]> =>
      unwrap(api.GET("/api/labs/launches", { params: { query: { discipline } } })),
  })
}

export function useLabMonitor(launchId: number) {
  return useQuery({
    queryKey: labKeys.monitor(launchId),
    queryFn: (): Promise<LabLaunch> =>
      unwrap(
        api.GET("/api/labs/launches/{launch_id}", {
          params: { path: { launch_id: launchId } },
        }),
      ),
    refetchInterval: (query) => (query.state.data?.status === "active" ? 2000 : false),
    enabled: launchId > 0,
  })
}

export function useStartLab() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: LabLaunchCreate) => {
      const request = { ...body, solo: body.solo ?? false }
      return unwrap(api.POST("/api/labs/launches", { body: request }))
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: labKeys.launches })
      void queryClient.invalidateQueries({ queryKey: ["dashboard"] })
    },
  })
}

export function useCloseLab() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (launchId: number) =>
      unwrap(
        api.POST("/api/labs/launches/{launch_id}/close", {
          params: { path: { launch_id: launchId } },
        }),
      ),
    onSuccess: (_data, launchId) => {
      void queryClient.invalidateQueries({ queryKey: labKeys.monitor(launchId) })
      void queryClient.invalidateQueries({ queryKey: labKeys.launches })
    },
  })
}

/** Значения частотного плана: задание пары РМ № 1 или группы РМ № 2 и № 3. */
export type PlanValues = Schemas["FrequencyPlanCreate"]["assignment"]

/**
 * Частотные планы РМ: № 1 по умолчанию задан на сервере, планы с № 2 создаёт преподаватель. После
 * любой правки каталог перечитывается — планы приходят в нём.
 */
export function useFrequencyPlans(labKey: string | undefined) {
  const queryClient = useQueryClient()
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["labs", "catalog"] })
  const path = (number: number) => ({ params: { path: { lab_key: labKey ?? "", number } } })
  const create = useMutation({
    mutationFn: (assignment: PlanValues) =>
      unwrap(
        api.POST("/api/labs/frequency-plans", {
          body: { lab_key: labKey as Lab["key"], assignment },
        }),
      ),
    onSuccess: refresh,
  })
  const update = useMutation({
    mutationFn: ({ number, assignment }: { number: number; assignment: PlanValues }) =>
      unwrap(
        api.PUT("/api/labs/frequency-plans/{lab_key}/{number}", {
          ...path(number),
          body: { assignment },
        }),
      ),
    onSuccess: refresh,
  })
  const remove = useMutation({
    mutationFn: (number: number) =>
      unwrap(api.DELETE("/api/labs/frequency-plans/{lab_key}/{number}", path(number))),
    onSuccess: refresh,
  })
  return { create, update, remove }
}

/** Оценки участникам запуска в журнал. Повторно — заменяют прежние. */
export function useGradeLab(launchId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: LabGrades) =>
      unwrap(
        api.POST("/api/labs/launches/{launch_id}/grades", {
          params: { path: { launch_id: launchId } },
          body,
        }),
      ),
    onSuccess: (launch) => {
      queryClient.setQueryData(labKeys.monitor(launchId), launch)
      // Оценки видны в карточке студента, группе и на главной.
      void invalidateRoster(queryClient)
    },
  })
}

/**
 * Схема прошлого запуска с модемами: пары модемов и (для той же группы) студенты. С labKey — только
 * от занятий с таким же размером пары: группа РМ № 2 не подходит для РМ № 1, и наоборот.
 */
export function modemLayoutQuery(groupId: number, labKey?: string) {
  return {
    queryKey: labKeys.modemLayout(groupId, labKey),
    queryFn: () =>
      unwrap(
        api.GET("/api/labs/modem-layout", {
          params: { query: { group_id: groupId, lab_key: labKey } },
        }),
      ),
    staleTime: 0,
  }
}

/**
 * Модемы справочника, собранные по рабочим местам аудитории: РМ № 1 — только парами, РМ № 2 и
 * № 3 — группами, каждый модем на месте своей роли.
 */
export function modemGroupsQuery(labKey: string) {
  return {
    queryKey: labKeys.modemGroups(labKey),
    queryFn: () =>
      unwrap(api.GET("/api/labs/modem-groups", { params: { query: { lab_key: labKey } } })),
    staleTime: 0,
  }
}

export function useModemLayout(groupId: number | undefined, labKey?: string) {
  return useQuery({ ...modemLayoutQuery(groupId ?? 0, labKey), enabled: groupId !== undefined })
}

export type LabBoard = Schemas["LabBoardOut"]

/**
 * Борда над каталогом: все идущие занятия всех дисциплин одним запросом. Ключ под labKeys.launches —
 * запуск и завершение занятия сбрасывают её вместе со списками запусков. Пока занятия идут, опрос
 * такой же, как на странице занятия; без них — реже, чтобы заметить запуск с другого компьютера.
 */
export function useLabBoard() {
  return useQuery({
    queryKey: [...labKeys.launches, "board"] as const,
    queryFn: () => unwrap(api.GET("/api/labs/board")),
    refetchInterval: (query) => (query.state.data?.launches.length ? 2000 : 10_000),
  })
}

/** Сменить режим подсказок идущего запуска: обучающийся увидит его при следующем опросе задания. */
export function useChangeHintMode(launchId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (hintMode: LabLaunch["hint_mode"]) =>
      unwrap(
        api.POST("/api/labs/launches/{launch_id}/mode", {
          params: { path: { launch_id: launchId } },
          body: { hint_mode: hintMode ?? "training" },
        }),
      ),
    onSuccess: (launch) => {
      queryClient.setQueryData(labKeys.monitor(launchId), launch)
      void queryClient.invalidateQueries({ queryKey: ["lessons"] })
    },
  })
}
