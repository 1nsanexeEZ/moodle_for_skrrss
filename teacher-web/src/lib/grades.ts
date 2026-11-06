const GRADE_STYLES: Record<number, string> = {
  5: "bg-grade-5/12 text-grade-5-ink ring-grade-5/28",
  4: "bg-grade-4/12 text-grade-4-ink ring-grade-4/28",
  3: "bg-grade-3/18 text-grade-3-ink ring-grade-3/35",
  2: "bg-grade-2/12 text-grade-2-ink ring-grade-2/28",
}

/** Цвета оценки 2–5 (средний балл округляется). */
export function gradeStyle(value: number): string {
  return GRADE_STYLES[Math.min(5, Math.max(2, Math.round(value)))]
}
