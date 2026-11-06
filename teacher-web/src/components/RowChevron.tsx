import { ChevronRight } from "lucide-react"

import { cn } from "@/lib/utils"

/**
 * Стрелка в конце строки-ссылки: проявляется и подъезжает при наведении на строку.
 * Родитель строки должен иметь класс `group`.
 */
export function RowChevron({ className }: { className?: string }) {
  return (
    <ChevronRight
      aria-hidden
      className={cn(
        "size-4 shrink-0 text-primary opacity-0 transition-[opacity,translate] duration-200 ease-soft group-hover:opacity-100 group-focus-visible:opacity-100 motion-safe:-translate-x-1.5 motion-safe:group-hover:translate-x-0 motion-safe:group-focus-visible:translate-x-0",
        className,
      )}
    />
  )
}
