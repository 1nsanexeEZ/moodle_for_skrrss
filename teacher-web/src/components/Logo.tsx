import { useId } from "react"

import { cn } from "@/lib/utils"

export function LogoMark({ className }: { className?: string }) {
  const gradientId = useId()
  return (
    <svg viewBox="0 0 32 32" className={cn("size-8 shrink-0", className)} aria-hidden>
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#5b5bf0" />
          <stop offset="1" stopColor="#8b5cf6" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill={`url(#${gradientId})`} />
      <rect x="8" y="8" width="3.4" height="16" rx="1.7" fill="#fff" />
      <rect x="8" y="8" width="15" height="3.4" rx="1.7" fill="#fff" />
      <rect x="8" y="14.3" width="10" height="3.4" rx="1.7" fill="#fff" />
      <rect x="8" y="20.6" width="15" height="3.4" rx="1.7" fill="#fff" />
      <circle cx="22.6" cy="16" r="2" fill="#c7d2fe" />
    </svg>
  )
}

export function Logo({ className, subtitle }: { className?: string; subtitle?: string }) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      <div className="leading-tight">
        <div className="text-[15px] font-semibold tracking-tight">Easy2</div>
        {subtitle && <div className="text-xs text-muted-foreground">{subtitle}</div>}
      </div>
    </div>
  )
}
