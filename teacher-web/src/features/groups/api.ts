import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query"

import { api, unwrap, type Schemas } from "@/lib/api/client"

export type Group = Schemas["GroupOut"]
export type StudentListItem = Schemas["StudentListItem"]
export type StudentName = Schemas["StudentName"]

export const groupKeys = {
  all: ["groups"] as const,
  detail: (id: number) => ["groups", id] as const,
  students: (id: number) => ["groups", id, "students"] as const,
}

/** После любых изменений состава групп обновляем всё, что от него зависит. */
export function invalidateRoster(queryClient: QueryClient) {
  return Promise.all([
    queryClient.invalidateQueries({ queryKey: groupKeys.all }),
    queryClient.invalidateQueries({ queryKey: ["students"] }),
    queryClient.invalidateQueries({ queryKey: ["dashboard"] }),
  ])
}

export function useGroups() {
  return useQuery({
    queryKey: groupKeys.all,
    queryFn: () => unwrap(api.GET("/api/groups")),
  })
}

export function useGroup(groupId: number) {
  return useQuery({
    queryKey: groupKeys.detail(groupId),
    queryFn: () =>
      unwrap(api.GET("/api/groups/{group_id}", { params: { path: { group_id: groupId } } })),
  })
}

export function useGroupStudents(groupId: number) {
  return useQuery({
    queryKey: groupKeys.students(groupId),
    queryFn: () =>
      unwrap(
        api.GET("/api/groups/{group_id}/students", { params: { path: { group_id: groupId } } }),
      ),
  })
}

export function useCreateGroup() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (name: string) => unwrap(api.POST("/api/groups", { body: { name } })),
    onSuccess: () => invalidateRoster(queryClient),
  })
}

export function useRenameGroup() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ groupId, name }: { groupId: number; name: string }) =>
      unwrap(
        api.PATCH("/api/groups/{group_id}", {
          params: { path: { group_id: groupId } },
          body: { name },
        }),
      ),
    onSuccess: () => invalidateRoster(queryClient),
  })
}

export function useDeleteGroup() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (groupId: number) =>
      unwrap(api.DELETE("/api/groups/{group_id}", { params: { path: { group_id: groupId } } })),
    // Не ждём перезагрузки: страница удалённого объекта успеет закрыться до ответа 404.
    onSuccess: () => {
      void invalidateRoster(queryClient)
    },
  })
}

export function useCreateStudent(groupId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas["StudentCreate"]) =>
      unwrap(
        api.POST("/api/groups/{group_id}/students", {
          params: { path: { group_id: groupId } },
          body,
        }),
      ),
    onSuccess: () => invalidateRoster(queryClient),
  })
}

export function useBulkCreateStudents(groupId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (students: StudentName[]) =>
      unwrap(
        api.POST("/api/groups/{group_id}/students/bulk", {
          params: { path: { group_id: groupId } },
          body: { students },
        }),
      ),
    onSuccess: () => invalidateRoster(queryClient),
  })
}

export function useRegenerateGroupCodes(groupId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () =>
      unwrap(
        api.POST("/api/groups/{group_id}/regenerate-codes", {
          params: { path: { group_id: groupId } },
        }),
      ),
    onSuccess: () => invalidateRoster(queryClient),
  })
}

export function useParseText() {
  return useMutation({
    mutationFn: (text: string) => unwrap(api.POST("/api/import/parse-text", { body: { text } })),
  })
}

export function useParseFile() {
  return useMutation({
    mutationFn: (file: File) =>
      unwrap(
        api.POST("/api/import/parse-file", {
          // openapi-fetch не умеет сам собирать multipart — передаём FormData как есть.
          body: { file: file as unknown as string },
          bodySerializer: () => {
            const form = new FormData()
            form.append("file", file)
            return form
          },
        }),
      ),
  })
}
