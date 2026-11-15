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
        // hsl, а не oklch: oklch с переменной сборка не переведёт, и в Chromium до 111 (Chrome 109
        // на Windows 7) кружок оставался без цвета.
        "bg-[hsl(var(--h),45%,91%)] text-[hsl(var(--h),45%,30%)]",
        "dark:bg-[hsl(var(--h),30%,25%)] dark:text-[hsl(var(--h),55%,84%)]",
        SIZES[size],
        className,
      )}
      aria-hidden
    >
      {initials(name)}
    </span>
  )
}
