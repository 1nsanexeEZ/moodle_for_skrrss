export type DisciplineKey = "skrrss" | "skrs"

export const DISCIPLINES: Record<DisciplineKey, { title: string; subtitle: string }> = {
  skrrss: { title: "СКРРСС", subtitle: "Спутниковые модемы" },
  skrs: { title: "СКРС", subtitle: "Радиостанции" },
}

export const DISCIPLINE_KEYS: DisciplineKey[] = ["skrrss", "skrs"]

export function isDisciplineKey(value: unknown): value is DisciplineKey {
  return value === "skrrss" || value === "skrs"
}
