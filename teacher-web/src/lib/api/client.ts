import createClient from "openapi-fetch"

import type { components, paths } from "./schema"

export type Schemas = components["schemas"]

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = "ApiError"
    this.status = status
  }
}

export const api = createClient<paths>({ baseUrl: "", credentials: "same-origin" })

function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const { detail } = body as { detail: unknown }
    if (typeof detail === "string") return detail
    if (Array.isArray(detail)) return "Проверьте правильность заполнения полей"
  }
  if (status === 413) return "Файл слишком большой"
  if (status >= 500) return "Ошибка сервера. Попробуйте ещё раз"
  return "Не удалось выполнить запрос"
}

type FetchResult<T> = { data?: T; error?: unknown; response: Response }

/** Превращает ответ openapi-fetch в данные или бросает ApiError с понятным сообщением. */
export async function unwrap<T>(request: Promise<FetchResult<T>>): Promise<T> {
  let result: FetchResult<T>
  try {
    result = await request
  } catch {
    throw new ApiError(0, "Нет связи с сервером Heimdall")
  }
  if (!result.response.ok) {
    throw new ApiError(result.response.status, errorMessage(result.error, result.response.status))
  }
  return result.data as T
}

export function isApiError(error: unknown, status?: number): error is ApiError {
  return error instanceof ApiError && (status === undefined || error.status === status)
}

export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "Что-то пошло не так"
}
