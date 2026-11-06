import type { DisciplineKey } from "@/features/disciplines/disciplines"
import type { Schemas } from "@/lib/api/client"

type DeviceStatus = NonNullable<Schemas["LabMemberOut"]["device_status"]>

export const INTEGRATION_LABELS: Record<
  Schemas["LabCatalogEntryOut"]["integration_status"],
  string
> = {
  simulator: "Симулятор",
  read_only: "Только чтение",
  server_polling: "Опрос сервером",
  planned: "В разработке",
}

const STAGE_LABELS: Record<DisciplineKey, Record<string, string>> = {
  skrrss: {
    waiting_for_client: "Ожидание подключения",
    client_connected: "Клиент подключён",
    observation_received: "Получены данные устройства",
    both_reports_operational: "Оба отчёта: Operation + UP · связь не доказана",
  },
  skrs: {
    waiting_for_client: "Ожидание подключения",
    client_connected: "Станция подключена",
    observation_received: "Получены данные станции",
    both_stations_on: "Обе станции включены",
    same_frequency: "Станции на одной частоте",
    exchange_observed: "Обмен в эфире зафиксирован",
  },
}

export function stageLabel(discipline: DisciplineKey, stage: string): string {
  return STAGE_LABELS[discipline][stage] ?? stage
}

/** Строка состояния устройства. Модем и радиостанция различаются полем protocol. */
export function describeDevice(status: DeviceStatus): string {
  if (status.protocol === "uhp20x") {
    return [
      status.device_model,
      status.unit_state,
      status.profile_state ? `профиль ${status.profile_state}` : null,
    ]
      .filter(Boolean)
      .join(" · ")
  }
  const state = status.powered ? (status.ptt ? "передача" : "приём") : "выключена"
  return `${status.frequency_khz.toLocaleString("ru-RU")} кГц · ${status.mode} · ${state}`
}
