const GRADE_STYLES: Record<number, string> = {
  5: "bg-grade-5/12 text-grade-5 ring-grade-5/25",
  4: "bg-grade-4/12 text-grade-4 ring-grade-4/25",
  3: "bg-grade-3/15 text-grade-3 ring-grade-3/30",
  2: "bg-grade-2/12 text-grade-2 ring-grade-2/25",
}

/** Цвета оценки 2–5 (средний балл округляется). */
export function gradeStyle(value: number): string {
  return GRADE_STYLES[Math.min(5, Math.max(2, Math.round(value)))]
}
