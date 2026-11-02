import {
  EllipsisVertical,
  ExternalLink,
  LoaderCircle,
  Pencil,
  Plus,
  RefreshCw,
  SatelliteDish,
  Trash2,
  Undo2,
} from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/ConfirmDialog"
import { EmptyState } from "@/components/EmptyState"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { errorText } from "@/lib/api/client"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useCheckModem, useDeleteModem, useModems, useUpdateModem, type Modem } from "./api"
import { ModemFormDialog } from "./ModemFormDialog"
import { formatAge, formatDbm, formatKhz, MODEM_STATES } from "./modemViews"

export function ModemsPage() {
  const { data: modems, isPending } = useModems()
  const [editing, setEditing] = useState<Modem | "new">()
  const [deleting, setDeleting] = useState<Modem>()
  const remove = useDeleteModem()

  const online = modems?.filter((modem) => modem.state === "online").length ?? 0
  const addButton = (
    <Button onClick={() => setEditing("new")}>
      <Plus />
      Добавить модем
    </Button>
  )

  return (
    <>
      <PageHeader
        title="Модемы"
        tag={<DisciplineTag discipline="skrrss" />}
        description="Спутниковые модемы UHP-20X аудитории. Сервер сам опрашивает их веб-интерфейс каждые 5 секунд и только читает данные — настройки модемов он не меняет."
        actions={modems?.length ? addButton : undefined}
      />

      {isPending ? (
        <InlineLoader />
      ) : !modems?.length ? (
        <EmptyState
          icon={SatelliteDish}
          title="Модемов пока нет"
          description="Добавьте модемы аудитории один раз: название стола и IP-адрес веб-интерфейса. Перед парой здесь будет видно, какие модемы на связи."
          actions={addButton}
        />
      ) : (
        <>
          <p className="mb-4 text-sm text-muted-foreground">
            {pluralize(modems.length, ["модем", "модема", "модемов"])}, на связи {online}
          </p>
          <div className="grid gap-4 xl:grid-cols-2">
            {modems.map((modem) => (
              <ModemCard
                key={modem.id}
                modem={modem}
                onEdit={() => setEditing(modem)}
                onDelete={() => setDeleting(modem)}
              />
            ))}
          </div>
        </>
      )}

      <ModemFormDialog
        open={editing !== undefined}
        onOpenChange={(open) => !open && setEditing(undefined)}
        modem={editing === "new" ? undefined : editing}
        suggestedTitle={`Стол ${(modems?.length ?? 0) + 1}`}
      />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(open) => !open && setDeleting(undefined)}
        title={`Удалить «${deleting?.title}»?`}
        description="Модем пропадёт из справочника, сервер перестанет его опрашивать. Сам модем не изменится."
        confirmLabel="Удалить"
        destructive
        pending={remove.isPending}
        onConfirm={() =>
          deleting &&
          remove.mutate(deleting.id, {
            onSuccess: () => {
              toast.success("Модем удалён")
              setDeleting(undefined)
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
    </>
  )
}

type ModemCardProps = {
  modem: Modem
  onEdit: () => void
  onDelete: () => void
}

function ModemCard({ modem, onEdit, onDelete }: ModemCardProps) {
  const check = useCheckModem()
  const update = useUpdateModem()
  const state = MODEM_STATES[modem.state]
  const { status, config } = modem
  const profile = config?.active_profile
  const scpc = status?.unit.mode && status.unit.mode !== "none"

  const forgetSerial = () =>
    update.mutate(
      { modemId: modem.id, body: { forget_serial: true } },
      {
        onSuccess: (saved) => {
          toast.success("Серийный номер сброшен, запомним новый при опросе")
          check.mutate(saved.id)
        },
        onError: (error) => toast.error(errorText(error)),
      },
    )

  return (
    <article className="flex flex-col overflow-hidden rounded-2xl border bg-card shadow-xs">
      <div className="flex items-start gap-4 p-5">
        <span
          className={cn(
            "flex size-11 shrink-0 items-center justify-center rounded-2xl",
            state.iconClass,
          )}
        >
          <SatelliteDish className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="truncate font-semibold">{modem.title}</h3>
            <Badge variant="secondary" className={state.badgeClass}>
              {state.label}
            </Badge>
          </div>
          <a
            href={modem.web_url}
            target="_blank"
            rel="noreferrer"
            className="mt-1 inline-flex items-center gap-1 font-mono text-xs text-muted-foreground hover:text-primary"
          >
            {modem.address}
            <ExternalLink className="size-3" />
          </a>
          <p className="mt-1 text-xs text-muted-foreground">
            {modem.serial_number
              ? `SN ${modem.serial_number} · ${modem.model ?? "UHP"} · ПО ${modem.software_version ?? "—"}`
              : "Серийный номер появится после первого опроса"}
          </p>
        </div>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label="Действия">
              <EllipsisVertical />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={onEdit}>
              <Pencil />
              Изменить
            </DropdownMenuItem>
            {modem.serial_number && (
              <DropdownMenuItem onSelect={forgetSerial}>
                <Undo2 />
                Модем заменён — забыть SN
              </DropdownMenuItem>
            )}
            <DropdownMenuItem variant="destructive" onSelect={onDelete}>
              <Trash2 />
              Удалить
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      {status && (
        <div className="grid grid-cols-3 gap-px border-t bg-border">
          <Indicator
            label="Профиль"
            ok={!!scpc && status.unit.state === "Operation"}
            value={scpc ? status.unit.mode : "не задан"}
            detail={scpc ? status.unit.state : undefined}
          />
          <Indicator
            label="Приём, DEM1"
            ok={status.demodulator.is_up}
            value={status.demodulator.is_up ? "есть несущая" : "нет несущей"}
            detail={`C/N ${status.demodulator.cn_db?.toFixed(1) ?? "—"} дБ`}
          />
          <Indicator
            label="Передача, MOD"
            ok={status.modulator.is_up}
            value={status.modulator.is_up ? "включена" : "выключена"}
            detail={formatDbm(status.modulator.set_level_dbm)}
          />
        </div>
      )}

      {profile && (
        <dl className="grid grid-cols-2 gap-x-4 gap-y-1 border-t px-5 py-3 text-xs">
          <dt className="text-muted-foreground">Приём</dt>
          <dd className="text-right font-mono">
            {formatKhz(profile.rx.frequency_khz)} · {profile.rx.symbol_rate_ksps} кСимв/с
          </dd>
          <dt className="text-muted-foreground">Передача</dt>
          {profile.tx ? (
            <dd className="text-right font-mono">
              {formatKhz(profile.tx.frequency_khz)} · {profile.tx.symbol_rate_ksps} кСимв/с
            </dd>
          ) : (
            // У станции DAMA вкладки TX нет: частоту передачи ей назначает центр.
            <dd className="text-right">задаёт центр DAMA</dd>
          )}
        </dl>
      )}

      {modem.last_error && (
        <p className="border-t bg-destructive/5 px-5 py-2.5 text-xs text-destructive">
          {modem.last_error}
        </p>
      )}

      {modem.config_error && (
        <p className="border-t bg-warning/10 px-5 py-2.5 text-xs text-foreground">
          {modem.config_error}
        </p>
      )}

      <div className="mt-auto flex items-center justify-between gap-3 border-t bg-muted/20 px-5 py-2.5">
        <span className="text-xs text-muted-foreground">
          {modem.status_at ? `Данные ${formatAge(modem.status_at)}` : "Ещё не опрашивался"}
        </span>
        <Button
          variant="outline"
          size="sm"
          disabled={check.isPending}
          onClick={() =>
            check.mutate(modem.id, { onError: (error) => toast.error(errorText(error)) })
          }
        >
          {check.isPending ? <LoaderCircle className="animate-spin" /> : <RefreshCw />}
          Проверить
        </Button>
      </div>
    </article>
  )
}

function Indicator({
  label,
  ok,
  value,
  detail,
}: {
  label: string
  ok: boolean
  value: string
  detail?: string
}) {
  return (
    <div className="bg-card px-4 py-3">
      <div className="text-[11px] font-medium tracking-wide text-muted-foreground uppercase">
        {label}
      </div>
      <div className="mt-1 flex items-start gap-1.5 text-sm font-medium">
        <span
          className={cn(
            "mt-1.5 size-2 shrink-0 rounded-full",
            ok ? "bg-success" : "bg-destructive",
          )}
        />
        <span className="leading-tight">{value}</span>
      </div>
      {detail && <div className="mt-0.5 text-xs text-muted-foreground">{detail}</div>}
    </div>
  )
}
