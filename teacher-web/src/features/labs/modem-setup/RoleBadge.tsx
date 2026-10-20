import { cn } from "@/lib/utils"

import { ROLE_TITLES, type ModemRole } from "./wiring"

/** Роль модема в паре DAMA: центр (DAMA hub) или станция (DAMA station). */
export function RoleBadge({ role, className }: { role: ModemRole; className?: string }) {
  return (
    <span
      title={role === "hub" ? "DAMA hub" : "DAMA station"}
      className={cn(
        "rounded-full px-2 py-0.5 text-[10px] font-semibold",
        role === "hub" ? "bg-primary/12 text-primary" : "bg-muted text-muted-foreground",
        className,
      )}
    >
      {ROLE_TITLES[role]}
    </span>
  )
}
