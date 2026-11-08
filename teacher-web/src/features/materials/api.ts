import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import type { DisciplineKey } from "@/features/disciplines/disciplines"
import { api, ApiError, unwrap, type Schemas } from "@/lib/api/client"

export type Material = Schemas["MaterialOut"]

export type MaterialUpload = {
  file: File
  title: string
  description: string
  discipline: DisciplineKey
}

export const materialKeys = {
  all: ["materials"] as const,
  list: (discipline: DisciplineKey) => [...materialKeys.all, discipline] as const,
}

export function useMaterials(discipline: DisciplineKey) {
  return useQuery({
    queryKey: materialKeys.list(discipline),
    queryFn: () => unwrap(api.GET("/api/materials", { params: { query: { discipline } } })),
  })
}

export function useUploadMaterial() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ file, title, description, discipline }: MaterialUpload) =>
      unwrap(
        api.POST("/api/materials", {
          // openapi-fetch не умеет сам собирать multipart — передаём FormData как есть.
          body: { file: file as unknown as string, title, discipline },
          bodySerializer: () => {
            const form = new FormData()
            form.append("file", file)
            form.append("title", title)
            form.append("discipline", discipline)
            if (description) form.append("description", description)
            return form
          },
        }),
      ),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: materialKeys.all }),
  })
}

export function useDeleteMaterial() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (materialId: number) =>
      unwrap(
        api.DELETE("/api/materials/{material_id}", {
          params: { path: { material_id: materialId } },
        }),
      ),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: materialKeys.all }),
  })
}

/** Скачать файл методички под исходным именем. */
export async function downloadMaterial(material: Material): Promise<void> {
  let response: Response
  try {
    response = await fetch(`/api/materials/${material.id}/download`, {
      credentials: "same-origin",
    })
  } catch {
    throw new ApiError(0, "Нет связи с сервером Heimdall")
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null
    throw new ApiError(response.status, body?.detail ?? "Не удалось скачать файл")
  }
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement("a")
  link.href = url
  link.download = material.filename
  link.click()
  URL.revokeObjectURL(url)
}
