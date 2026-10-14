import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api, isApiError, unwrap, type Schemas } from "@/lib/api/client"

export type Teacher = Schemas["TeacherOut"]

export const authKeys = {
  status: ["auth", "status"] as const,
  me: ["auth", "me"] as const,
}

export function useAuthStatus() {
  return useQuery({
    queryKey: authKeys.status,
    queryFn: () => unwrap(api.GET("/api/auth/status")),
    staleTime: Infinity,
  })
}

/** Текущий преподаватель или null, если вход не выполнен. */
export function useMe() {
  return useQuery({
    queryKey: authKeys.me,
    queryFn: async (): Promise<Teacher | null> => {
      try {
        return await unwrap(api.GET("/api/auth/me"))
      } catch (error) {
        if (isApiError(error, 401)) return null
        throw error
      }
    },
    staleTime: 5 * 60_000,
  })
}

export function useRegister() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas["RegisterRequest"]) =>
      unwrap(api.POST("/api/auth/register", { body })),
    onSuccess: (teacher) => {
      queryClient.setQueryData(authKeys.status, { setup_required: false })
      queryClient.setQueryData(authKeys.me, teacher)
    },
  })
}

export function useLogin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas["LoginRequest"]) => unwrap(api.POST("/api/auth/login", { body })),
    onSuccess: (teacher) => queryClient.setQueryData(authKeys.me, teacher),
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => unwrap(api.POST("/api/auth/logout")),
    onSettled: () => {
      queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth" })
      queryClient.setQueryData(authKeys.me, null)
    },
  })
}

export function useUpdateProfile() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas["ProfileUpdate"]) => unwrap(api.PATCH("/api/auth/me", { body })),
    onSuccess: (teacher) => queryClient.setQueryData(authKeys.me, teacher),
  })
}

export function useChangePassword() {
  return useMutation({
    mutationFn: (body: Schemas["PasswordChange"]) =>
      unwrap(api.POST("/api/auth/password", { body })),
  })
}
