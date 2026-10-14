import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api, unwrap, type Schemas } from "@/lib/api/client"

export type Lab = Schemas["LabCatalogItem"]
export type LabStudent = Schemas["LabStudentOut"]
export type LabLaunch = Schemas["LabLaunchOut"]
export type LabLaunchCreate = Schemas["LabLaunchCreate"]

export const labKeys = {
  catalog: ["labs", "catalog"] as const,
  launches: ["labs", "launches"] as const,
  monitor: (id: number) => ["labs", "launches", id] as const,
  students: (groupId: number | undefined) => ["labs", "groups", groupId, "students"] as const,
}

export function useLabCatalog() {
  return useQuery({
    queryKey: labKeys.catalog,
    queryFn: () => unwrap(api.GET("/api/labs/catalog")),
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
  return useQuery({
    queryKey: labKeys.launches,
    queryFn: () => unwrap(api.GET("/api/labs/launches")),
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
