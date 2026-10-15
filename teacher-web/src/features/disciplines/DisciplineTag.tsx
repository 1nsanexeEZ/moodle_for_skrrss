import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

import { DISCIPLINES, type DisciplineKey } from "./disciplines"

/** Метка дисциплины рядом с заголовком: показывает, к какой дисциплине относится экран. */
export function DisciplineTag({
  discipline,
  className,
}: {
  discipline: DisciplineKey
  className?: string
}) {
  return (
    <Badge
      variant="outline"
      className={cn("border-primary/30 bg-primary/5 font-semibold text-primary", className)}
    >
      {DISCIPLINES[discipline].title}
    </Badge>
  )
}
