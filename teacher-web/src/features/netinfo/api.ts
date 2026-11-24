import { useQuery } from "@tanstack/react-query"

import { api, unwrap, type Schemas } from "@/lib/api/client"

export type NetInfoRow = Schemas["NetInfoRowOut"]
export type NetAdapter = Schemas["NetAdapter"]

/** Приложение обучающегося присылает сеть раз в минуту, кабинет перечитывает таблицу каждые 10 с. */
export function useNetInfo() {
  return useQuery({
    queryKey: ["netinfo"],
    queryFn: () => unwrap(api.GET("/api/netinfo")),
    refetchInterval: 10_000,
  })
}
