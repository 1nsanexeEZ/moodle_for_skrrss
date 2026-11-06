import { Handle, Position, type Node, type NodeProps } from "@xyflow/react"
import { SatelliteDish, TriangleAlert, User } from "lucide-react"

import type { Modem } from "@/features/modems/api"
import { cn } from "@/lib/utils"

import { RoleBadge } from "./RoleBadge"
import type { ModemRole } from "./wiring"

export type StudentNodeData = {
  name: string
  seat?: string
  /** Сдан ли тест-допуск к занятию; null — допуск не требуется. */
  admitted?: boolean | null
}
export type StudentNodeType = Node<StudentNodeData, "student">

export type ModemNodeData = {
  modem: Modem
  /** Подпись пары, если модем уже в паре: «Пара 1». */
  pair?: string
  /** Роль в своей паре: центр или станция DAMA, станция № 1 или № 2 Р-448ТН. */
  role?: ModemRole
  warning?: string
}
export type ModemNodeType = Node<ModemNodeData, "modem">

const HANDLE =
  "!size-3.5 !border-2 !border-background !bg-primary transition-transform hover:!scale-125"

export function StudentNode({ data, selected }: NodeProps<StudentNodeType>) {
  return (
    <div
      className={cn(
        "flex w-56 items-center gap-2.5 rounded-xl border bg-card px-3 py-2 shadow-xs",
        data.seat && "border-primary/40",
        data.admitted === false && "border-destructive/50",
        selected && "ring-2 ring-ring",
      )}
    >
      <span
        className={cn(
          "flex size-7 shrink-0 items-center justify-center rounded-full",
          data.seat ? "bg-primary/15 text-primary" : "bg-muted text-muted-foreground",
        )}
      >
        <User className="size-3.5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{data.name}</span>
        <span className="block truncate text-[11px] text-muted-foreground">
          {data.seat ? `за модемом «${data.seat}»` : "не за модемом"}
        </span>
        {data.admitted === false && (
          <span className="block truncate text-[11px] font-medium text-destructive">
            не сдан тест-допуск
          </span>
        )}
      </span>
      <Handle id="out" type="source" position={Position.Right} className={HANDLE} />
    </div>
  )
}

const STATE_DOT: Record<Modem["state"], string> = {
  online: "bg-success",
  offline: "bg-destructive",
  wrong_device: "bg-warning",
  unknown: "bg-muted-foreground/50",
}

export function ModemNode({ data, selected }: NodeProps<ModemNodeType>) {
  const { modem } = data
  const status = modem.status
  const mode =
    status?.unit.mode && status.unit.mode !== "none" ? status.unit.mode : "профиль не задан"
  return (
    <div
      className={cn(
        "w-64 rounded-xl border bg-card shadow-xs",
        data.pair && "border-success/50",
        selected && "ring-2 ring-ring",
      )}
    >
      <Handle id="student" type="target" position={Position.Left} className={HANDLE} />
      <div className="flex items-center gap-2.5 px-3 pt-2.5">
        <span className="flex size-7 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
          <SatelliteDish className="size-3.5" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-1.5">
            <span className={cn("size-2 shrink-0 rounded-full", STATE_DOT[modem.state])} />
            <span className="truncate text-sm font-semibold">{modem.title}</span>
          </span>
          <span className="block truncate font-mono text-[11px] text-muted-foreground">
            {modem.address}
          </span>
        </span>
        {(data.pair || data.role) && (
          <span className="flex shrink-0 flex-col items-end gap-1">
            {data.pair && (
              <span className="rounded-full bg-success/12 px-2 py-0.5 text-[10px] font-semibold text-success">
                {data.pair}
              </span>
            )}
            {data.role && <RoleBadge role={data.role} />}
          </span>
        )}
      </div>
      <div className="px-3 pt-1.5 pb-2.5 text-[11px] text-muted-foreground">
        {modem.state === "online" ? mode : "нет связи с модемом"}
        {data.warning && (
          <span className="mt-1 flex items-start gap-1 text-warning">
            <TriangleAlert className="mt-px size-3 shrink-0" />
            {data.warning}
          </span>
        )}
      </div>
      {/* Точка пары: тяните к такой же точке другого модема. */}
      <Handle
        id="link"
        type="source"
        position={Position.Right}
        className={cn(HANDLE, "!bg-success")}
      />
    </div>
  )
}
