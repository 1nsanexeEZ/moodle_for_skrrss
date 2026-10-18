import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"

import { api, unwrap, type Schemas } from "@/lib/api/client"

export type Modem = Schemas["LabModemOut"]
export type ModemInput = Schemas["LabModemIn"]
export type ModemUpdate = Schemas["LabModemUpdate"]

export const modemKeys = {
  all: ["modems"] as const,
}

/** Сервер опрашивает модемы каждые 5 секунд — кабинет подтягивает свежий снимок так же. */
export function useModems() {
  return useQuery({
    queryKey: modemKeys.all,
    queryFn: () => unwrap(api.GET("/api/labs/modems")),
    refetchInterval: 5000,
  })
}

function useModemMutation<TVariables, TData>(
  mutationFn: (variables: TVariables) => Promise<TData>,
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: modemKeys.all }),
  })
}

export function useCreateModem() {
  return useModemMutation((body: ModemInput) => unwrap(api.POST("/api/labs/modems", { body })))
}

export function useUpdateModem() {
  return useModemMutation(({ modemId, body }: { modemId: number; body: ModemUpdate }) =>
    unwrap(
      api.PATCH("/api/labs/modems/{modem_id}", { params: { path: { modem_id: modemId } }, body }),
    ),
  )
}

export function useDeleteModem() {
  return useModemMutation((modemId: number) =>
    unwrap(api.DELETE("/api/labs/modems/{modem_id}", { params: { path: { modem_id: modemId } } })),
  )
}

export function useCheckModem() {
  return useModemMutation((modemId: number) =>
    unwrap(
      api.POST("/api/labs/modems/{modem_id}/check", { params: { path: { modem_id: modemId } } }),
    ),
  )
}
