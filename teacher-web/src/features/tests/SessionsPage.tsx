import { MonitorPlay, Radio } from "lucide-react"
import { Link } from "react-router"

import { EmptyState } from "@/components/EmptyState"
import { PageHeader } from "@/components/PageHeader"
import { RowChevron } from "@/components/RowChevron"
import { InlineLoader } from "@/components/StatusScreens"
import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { formatDateTime } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useTestSessions } from "./api"

export function SessionsPage() {
  const { data: sessions, isPending } = useTestSessions()
  const { discipline } = useDiscipline()

  return (
    <>
      <PageHeader
        back={{ to: "/tests", label: "К тестам" }}
        title="Запуски тестов"
        tag={<DisciplineTag discipline={discipline} />}
        description="Открытые и завершённые запуски тестов для групп"
      />

      {isPending ? (
        <InlineLoader />
      ) : !sessions?.length ? (
        <EmptyState
          icon={MonitorPlay}
          title="Пока нет запусков"
          description="Запустите опубликованный тест для группы со страницы «Тесты» — он появится здесь, и вы сможете следить за ходом."
        />
      ) : (
        <div className="space-y-3">
          {sessions.map((session) => {
            const open = session.status === "open"
            return (
              <Link
                key={session.id}
                to={`/tests/sessions/${session.id}`}
                className="group flex lift items-center gap-4 rounded-2xl bg-card p-4 shadow-card"
              >
                <span
                  className={cn(
                    "flex size-11 shrink-0 items-center justify-center rounded-xl",
                    open ? "bg-success/12 text-success" : "bg-muted text-muted-foreground",
                  )}
                >
                  <Radio className={cn("size-5", open && "animate-pulse")} />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="truncate font-semibold">{session.test_title}</div>
                  <div className="mt-0.5 text-xs text-muted-foreground">
                    Группа {session.group_name} · запущен {formatDateTime(session.starts_at)}
                  </div>
                </div>
                <span
                  className={cn(
                    "rounded-full px-2.5 py-0.5 text-xs font-medium",
                    open
                      ? "bg-success/12 text-success ring-1 ring-success/25 ring-inset"
                      : "bg-muted text-muted-foreground",
                  )}
                >
                  {open ? "Идёт" : "Завершён"}
                </span>
                <RowChevron className="-ml-2" />
              </Link>
            )
          })}
        </div>
      )}
    </>
  )
}
