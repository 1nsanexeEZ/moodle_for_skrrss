import type { CSSProperties } from "react"

import { hueFromString, initials } from "@/lib/format"
import { cn } from "@/lib/utils"

const SIZES = {
  sm: "size-8 text-xs",
  md: "size-10 text-sm",
  lg: "size-16 text-xl",
}

export function StudentAvatar({
  name,
  size = "sm",
  className,
}: {
  name: string
  size?: keyof typeof SIZES
  className?: string
}) {
  const style = { "--h": hueFromString(name) } as CSSProperties
  return (
    <span
      style={style}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full font-semibold select-none",
        "bg-[oklch(0.93_0.045_var(--h))] text-[oklch(0.42_0.11_var(--h))]",
        "dark:bg-[oklch(0.33_0.06_var(--h))] dark:text-[oklch(0.88_0.07_var(--h))]",
        SIZES[size],
        className,
      )}
      aria-hidden
    >
      {initials(name)}
    </span>
  )
}
