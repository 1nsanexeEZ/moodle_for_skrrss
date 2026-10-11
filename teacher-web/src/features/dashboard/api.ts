import { useQuery } from "@tanstack/react-query"

import { api, unwrap } from "@/lib/api/client"

export function useDashboardSummary() {
  return useQuery({
    queryKey: ["dashboard", "summary"],
    queryFn: () => unwrap(api.GET("/api/dashboard/summary")),
  })
}

export function useServerHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: () => unwrap(api.GET("/api/health")),
    staleTime: Infinity,
  })
}
