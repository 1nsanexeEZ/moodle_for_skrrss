import { cn } from "@/lib/utils"

import { ROLE_TITLES, type ModemRole } from "./wiring"

const ROLE_HINTS: Record<ModemRole, string> = {
  hub: "DAMA hub",
  station: "DAMA station",
  station1: "Р-448ТН, станция № 1: частоты и адреса из задания для станции № 1",
  station2: "Р-448ТН, станция № 2: частоты и адреса из задания для станции № 2",
}

/** Роль модема в паре: центр или станция DAMA, станция № 1 или № 2 Р-448ТН. */
export function RoleBadge({ role, className }: { role: ModemRole; className?: string }) {
  return (
    <span
      title={ROLE_HINTS[role]}
      className={cn(
        "rounded-full px-2 py-0.5 text-[10px] font-semibold whitespace-nowrap",
        role === "hub" || role === "station1"
          ? "bg-primary/12 text-primary"
          : "bg-muted text-muted-foreground",
        className,
      )}
    >
      {ROLE_TITLES[role]}
    </span>
  )
}
