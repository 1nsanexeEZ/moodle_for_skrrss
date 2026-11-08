// Те же правила проверяет сервер (services/materials.py); здесь — чтобы не гонять файл зря.
export const MATERIAL_EXTENSIONS = ["pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "txt"]
const MAX_MATERIAL_MB = 50

export const MATERIAL_ACCEPT = MATERIAL_EXTENSIONS.map((extension) => `.${extension}`).join(",")

/** Что не так с выбранным файлом; undefined — файл подходит. */
export function materialFileProblem(file: File | undefined): string | undefined {
  if (!file) return "Выберите файл"
  const extension = file.name.includes(".") ? file.name.split(".").pop()?.toLowerCase() : undefined
  if (!extension || !MATERIAL_EXTENSIONS.includes(extension)) {
    return `Подойдут файлы: ${MATERIAL_EXTENSIONS.join(", ")}`
  }
  if (file.size === 0) return "Файл пустой"
  if (file.size > MAX_MATERIAL_MB * 1024 * 1024) return `Файл больше ${MAX_MATERIAL_MB} МБ`
  return undefined
}

/** «Методичка 1.pdf» → «Методичка 1»: название по умолчанию. */
export function titleFromFilename(filename: string): string {
  return filename.replace(/\.[^.]+$/, "")
}

/** 1 288 490 → «1,2 МБ» */
export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} Б`
  const kilobytes = bytes / 1024
  if (kilobytes < 1024) return `${Math.round(kilobytes)} КБ`
  return `${(kilobytes / 1024).toFixed(1).replace(".", ",")} МБ`
}
