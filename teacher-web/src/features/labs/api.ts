import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import type { DisciplineKey } from "@/features/disciplines/disciplines"
import { api, unwrap, type Schemas } from "@/lib/api/client"

export type Lab = Schemas["LabCatalogItem"]
export type LabStudent = Schemas["LabStudentOut"]
export type LabLaunch = Schemas["LabLaunchOut"]
export type LabLaunchCreate = Schemas["LabLaunchCreate"]

export const labKeys = {
  catalog: (discipline: DisciplineKey) => ["labs", "catalog", discipline] as const,
  // Префикс ["labs", "launches", "list"] сбрасывает списки всех дисциплин разом.
  launches: ["labs", "launches", "list"] as const,
  launchList: (discipline: DisciplineKey) => ["labs", "launches", "list", discipline] as const,
  monitor: (id: number) => ["labs", "launches", "detail", id] as const,
  students: (groupId: number | undefined) => ["labs", "groups", groupId, "students"] as const,
}

export function useLabCatalog() {
  const { discipline } = useDiscipline()
  return useQuery({
    queryKey: labKeys.catalog(discipline),
    queryFn: () => unwrap(api.GET("/api/labs/catalog", { params: { query: { discipline } } })),
  })
}

export function useLabGroupStudents(groupId: number | undefined) {
  return useQuery({
    queryKey: labKeys.students(groupId),
    queryFn: () =>
      unwrap(
        api.GET("/api/labs/groups/{group_id}/students", {
          params: { path: { group_id: groupId! } },
        }),
      ),
    enabled: groupId !== undefined,
  })
}

export function useLabLaunches() {
  const { discipline } = useDiscipline()
  return useQuery({
    queryKey: labKeys.launchList(discipline),
    queryFn: () => unwrap(api.GET("/api/labs/launches", { params: { query: { discipline } } })),
  })
}

export function useLabMonitor(launchId: number) {
  return useQuery({
    queryKey: labKeys.monitor(launchId),
    queryFn: () =>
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
    mutationFn: (body: LabLaunchCreate) => unwrap(api.POST("/api/labs/launches", { body })),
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
