import { cn } from "@/lib/utils"

import { ROLE_TITLES, type ModemRole } from "./wiring"

const ROLE_HINTS: Record<ModemRole, string> = {
  hub: "DAMA hub",
  station: "DAMA station",
  station1: "Р-448ТН, станция № 1: частоты и адреса из задания для станции № 1",
  station2: "Р-448ТН, станция № 2: частоты и адреса из задания для станции № 2",
  rm2_hub: "РМ № 2: центр сети, DAMA hub",
  rm2_inroute: "РМ № 2: приём обратного канала, DAMA inroute",
  rm2_station1: "РМ № 2: первая станция, DAMA station",
  rm2_station2: "РМ № 2: вторая станция, DAMA station",
  rm3_hub: "РМ № 3: центр сети, MF hub",
  rm3_station1: "РМ № 3: первая станция, Star station",
  rm3_station2: "РМ № 3: вторая станция, Star station",
  rm3_station3: "РМ № 3: третья станция, Star station",
}

/** Роль модема в паре или группе: центр или станция DAMA, станция Р-448ТН, роль в группе. */
export function RoleBadge({ role, className }: { role: ModemRole; className?: string }) {
  return (
    <span
      title={ROLE_HINTS[role]}
      className={cn(
        "rounded-full px-2 py-0.5 text-[10px] font-semibold whitespace-nowrap",
        role === "hub" || role === "station1" || role === "rm2_hub" || role === "rm3_hub"
          ? "bg-primary/12 text-primary"
          : "bg-muted text-muted-foreground",
        className,
      )}
    >
      {ROLE_TITLES[role]}
    </span>
  )
}
