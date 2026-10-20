import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { authKeys } from "@/features/auth/api"
import { ApiError, api, unwrap, type Schemas } from "@/lib/api/client"

export type BackupImportResult = Schemas["BackupImportOut"]

const adminKeys = { teachers: ["admin", "teachers"] as const }

export function useTeachers() {
  return useQuery({
    queryKey: adminKeys.teachers,
    queryFn: () => unwrap(api.GET("/api/admin/teachers")),
  })
}

export function useSetAdmin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, isAdmin }: { id: number; isAdmin: boolean }) =>
      unwrap(
        api.PATCH("/api/admin/teachers/{teacher_id}", {
          params: { path: { teacher_id: id } },
          body: { is_admin: isAdmin },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: adminKeys.teachers }),
  })
}

/** Скачать копию: сервер отдаёт файл с именем heimdall-backup-<дата>.json. */
export async function downloadBackup(): Promise<void> {
  let response: Response
  try {
    response = await fetch("/api/backup/export", { credentials: "same-origin" })
  } catch {
    throw new ApiError(0, "Нет связи с сервером Heimdall")
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null
    throw new ApiError(response.status, body?.detail ?? "Не удалось выгрузить копию")
  }
  const name =
    /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "")?.[1] ??
    "heimdall-backup.json"
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement("a")
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
}

export function useImportBackup() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (file: File) =>
      unwrap(
        api.POST("/api/backup/import", {
          // openapi-fetch не умеет сам собирать multipart — передаём FormData как есть.
          body: { file: file as unknown as string },
          bodySerializer: () => {
            const form = new FormData()
            form.append("file", file)
            return form
          },
        }),
      ),
    // Данные заменены, сессии сброшены: всё закэшированное устарело, нужно войти заново.
    onSuccess: () => {
      queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth" })
      queryClient.setQueryData(authKeys.me, null)
    },
  })
}
