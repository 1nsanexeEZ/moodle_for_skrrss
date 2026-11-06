import { useId } from "react"

import { APP_NAME } from "@/lib/authors"
import { cn } from "@/lib/utils"

/**
 * Знак Heimdall: руна ᚺ («H» старшего футарка), правая стойка — антенна с радиоволнами.
 * Фон — «северное сияние». Тот же рисунок в public/favicon.svg и в лаунчере сервера.
 */
export function LogoMark({ className }: { className?: string }) {
  const gradientId = useId()
  return (
    <svg viewBox="0 0 32 32" className={cn("size-8 shrink-0", className)} aria-hidden>
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#0f8a80" />
          <stop offset="0.5" stopColor="#1b5d96" />
          <stop offset="1" stopColor="#4b2a91" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill={`url(#${gradientId})`} />
      <g fill="none" strokeLinecap="round">
        <path
          d="M22.14 4.37A8 8 0 0 1 22.14 16.63"
          stroke="#7af0de"
          strokeWidth="2"
          opacity="0.6"
        />
        <path d="M19.89 7.05A4.5 4.5 0 0 1 19.89 13.95" stroke="#7af0de" strokeWidth="2" />
        <path d="M8 10.5V25.5M17 10.5V25.5M8 16L17 20" stroke="#fff" strokeWidth="3" />
      </g>
      <circle cx="17" cy="10.5" r="2.1" fill="#fff" />
    </svg>
  )
}

export function Logo({
  className,
  markClassName,
  subtitle,
}: {
  className?: string
  /** Доп. классы для знака, например тень плитки в боковом меню. */
  markClassName?: string
  subtitle?: string
}) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <LogoMark className={markClassName} />
      <div className="leading-tight">
        <div className="text-[15px] font-semibold tracking-tight">{APP_NAME}</div>
        {subtitle && <div className="text-xs text-muted-foreground">{subtitle}</div>}
      </div>
    </div>
  )
}
