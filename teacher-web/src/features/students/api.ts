import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { invalidateRoster } from "@/features/groups/api"
import { api, unwrap, type Schemas } from "@/lib/api/client"

export type Student = Schemas["StudentWithGroup"]
export type Grade = Schemas["GradeOut"]

export const studentKeys = {
  detail: (id: number) => ["students", id] as const,
  grades: (id: number) => ["students", id, "grades"] as const,
  search: (query: string) => ["students", "search", query] as const,
}

export function useStudent(studentId: number) {
  return useQuery({
    queryKey: studentKeys.detail(studentId),
    queryFn: () =>
      unwrap(
        api.GET("/api/students/{student_id}", { params: { path: { student_id: studentId } } }),
      ),
  })
}

export function useStudentSearch(query: string) {
  const trimmed = query.trim()
  return useQuery({
    queryKey: studentKeys.search(trimmed),
    queryFn: () =>
      unwrap(api.GET("/api/students", { params: { query: { search: trimmed, limit: 8 } } })),
    enabled: trimmed.length >= 2,
    staleTime: 10_000,
  })
}

export function useUpdateStudent() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ studentId, body }: { studentId: number; body: Schemas["StudentUpdate"] }) =>
      unwrap(
        api.PATCH("/api/students/{student_id}", {
          params: { path: { student_id: studentId } },
          body,
        }),
      ),
    onSuccess: () => invalidateRoster(queryClient),
  })
}

export function useDeleteStudent() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (studentId: number) =>
      unwrap(
        api.DELETE("/api/students/{student_id}", { params: { path: { student_id: studentId } } }),
      ),
    // Не ждём перезагрузки: страница удалённого объекта успеет закрыться до ответа 404.
    onSuccess: () => {
      void invalidateRoster(queryClient)
    },
  })
}

export function useRegenerateCode() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (studentId: number) =>
      unwrap(
        api.POST("/api/students/{student_id}/regenerate-code", {
          params: { path: { student_id: studentId } },
        }),
      ),
    onSuccess: () => invalidateRoster(queryClient),
  })
}

export function useGrades(studentId: number) {
  return useQuery({
    queryKey: studentKeys.grades(studentId),
    queryFn: () =>
      unwrap(
        api.GET("/api/students/{student_id}/grades", {
          params: { path: { student_id: studentId } },
        }),
      ),
  })
}

export function useAddGrade(studentId: number) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas["GradeCreate"]) =>
      unwrap(
        api.POST("/api/students/{student_id}/grades", {
          params: { path: { student_id: studentId } },
          body,
        }),
      ),
    onSuccess: () => invalidateRoster(queryClient),
  })
}

export function useUpdateGrade() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ gradeId, body }: { gradeId: number; body: Schemas["GradeUpdate"] }) =>
      unwrap(
        api.PATCH("/api/grades/{grade_id}", { params: { path: { grade_id: gradeId } }, body }),
      ),
    onSuccess: () => invalidateRoster(queryClient),
  })
}

export function useDeleteGrade() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (gradeId: number) =>
      unwrap(api.DELETE("/api/grades/{grade_id}", { params: { path: { grade_id: gradeId } } })),
    onSuccess: () => invalidateRoster(queryClient),
  })
}
