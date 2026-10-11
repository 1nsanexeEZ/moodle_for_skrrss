import { Check, Copy } from "lucide-react"
import { useState } from "react"

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"

type CodePillProps = {
  code: string
  /** Скрывать код точками (например, когда экран выводится на проектор). */
  hidden?: boolean
  size?: "sm" | "lg"
  className?: string
}

export function CodePill({ code, hidden = false, size = "sm", className }: CodePillProps) {
  const [copied, setCopied] = useState(false)

  async function copy(event: React.MouseEvent) {
    event.stopPropagation()
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      // буфер обмена недоступен (например, не https) — просто ничего не делаем
    }
  }

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md bg-muted font-mono font-semibold tracking-[0.2em]",
        size === "sm" ? "h-7 pr-1 pl-2 text-sm" : "h-11 pr-1.5 pl-3.5 text-xl",
        className,
      )}
    >
      <span className="tabular">{hidden ? "••••" : code}</span>
      {!hidden && (
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              type="button"
              onClick={copy}
              className="rounded p-1 text-muted-foreground transition-colors hover:bg-background hover:text-foreground"
              aria-label="Скопировать код"
            >
              {copied ? <Check className="size-3.5 text-success" /> : <Copy className="size-3.5" />}
            </button>
          </TooltipTrigger>
          <TooltipContent>{copied ? "Скопировано" : "Скопировать"}</TooltipContent>
        </Tooltip>
      )}
    </span>
  )
}
