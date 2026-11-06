import { formatAverage } from "@/lib/format"
import { gradeStyle } from "@/lib/grades"
import { cn } from "@/lib/utils"

type GradeBadgeProps = {
  /** Оценка 2–5 или средний балл; null — оценок нет. */
  value: number | null | undefined
  size?: "sm" | "md" | "lg"
  className?: string
}

const SIZES = {
  sm: "h-6 min-w-6 px-1.5 text-xs rounded-[8px]",
  md: "h-8 min-w-8 px-2 text-[13px] rounded-[10px]",
  lg: "h-12 min-w-12 px-3 text-xl rounded-xl",
}

export function GradeBadge({ value, size = "md", className }: GradeBadgeProps) {
  if (value == null) {
    return (
      <span
        className={cn(
          "inline-flex items-center justify-center text-muted-foreground",
          SIZES[size],
          className,
        )}
      >
        —
      </span>
    )
  }
  const text = Number.isInteger(value) ? String(value) : formatAverage(value)
  return (
    <span
      className={cn(
        "inline-flex items-center justify-center font-bold tabular ring-1 ring-inset",
        gradeStyle(value),
        SIZES[size],
        className,
      )}
    >
      {text}
    </span>
  )
}
