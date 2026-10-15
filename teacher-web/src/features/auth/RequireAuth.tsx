import { Navigate, Outlet, useLocation } from "react-router"

import { FullscreenLoader, ServerUnavailable } from "@/components/StatusScreens"
import { DisciplineProvider } from "@/features/disciplines/DisciplineProvider"

import { useAuthStatus, useMe } from "./api"

/** Пропускает дальше только вошедшего преподавателя; иначе — на регистрацию или вход. */
export function RequireAuth() {
  const status = useAuthStatus()
  const me = useMe()
  const location = useLocation()

  if (status.isPending || me.isPending) return <FullscreenLoader />
  if (status.isError || me.isError) {
    return (
      <ServerUnavailable
        onRetry={() => {
          void status.refetch()
          void me.refetch()
        }}
      />
    )
  }
  if (status.data.setup_required) return <Navigate to="/register" replace />
  if (!me.data) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return (
    <DisciplineProvider key={me.data.id} teacherId={me.data.id}>
      <Outlet />
    </DisciplineProvider>
  )
}
