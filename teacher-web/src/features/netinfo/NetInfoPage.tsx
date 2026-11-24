import { Network } from "lucide-react"
import { Link } from "react-router"

import { EmptyState } from "@/components/EmptyState"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { formatAge } from "@/features/modems/modemViews"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useNetInfo, type NetAdapter } from "./api"

/** Приложение шлёт сеть раз в минуту: снимок старше двух минут — компьютер, вероятно, уже не на связи. */
const STALE_AFTER_MS = 2 * 60 * 1000

export function NetInfoPage() {
  const { data, isPending } = useNetInfo()
  const rows = data?.rows ?? []
  // Время сервера из ответа: возраст снимков не зависит от часов этого компьютера.
  const now = data ? new Date(data.now).getTime() : 0

  return (
    <>
      <PageHeader
        title="Сеть обучающихся"
        description="Адрес, маска и шлюз компьютеров, на которых обучающиеся вошли в приложение. Приложение присылает их раз в минуту, таблица обновляется сама."
      />

      {isPending ? (
        <InlineLoader />
      ) : !rows.length ? (
        <EmptyState
          icon={Network}
          title="Пока никто не прислал сеть"
          description="Строка появится, когда обучающийся войдёт в приложение Heimdall Student. Здесь видны компьютеры, приславшие данные за последние 10 минут."
        />
      ) : (
        <>
          <p className="mb-4 text-sm text-muted-foreground">
            {pluralize(rows.length, ["компьютер", "компьютера", "компьютеров"])}
          </p>
          <div className="rounded-2xl bg-card shadow-card">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead className="pl-4">РМ</TableHead>
                  <TableHead>Обучающийся</TableHead>
                  <TableHead>Сеть</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((row) => {
                  const stale = now - new Date(row.reported_at).getTime() > STALE_AFTER_MS
                  return (
                    <TableRow
                      key={row.device_id}
                      className={cn("align-top", stale && "text-muted-foreground")}
                    >
                      <TableCell className="pl-4 whitespace-normal">
                        {row.workplace && row.launch_id ? (
                          <Link
                            to={`/labs/launches/${row.launch_id}`}
                            className="font-medium hover:underline"
                          >
                            {row.workplace}
                          </Link>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </TableCell>
                      <TableCell className="whitespace-normal">
                        <Link
                          to={`/students/${row.student_id}`}
                          className="font-medium hover:underline"
                        >
                          {row.full_name}
                        </Link>
                        <div className="text-xs text-muted-foreground">
                          {[row.group_name, row.device_name].filter(Boolean).join(" · ")}
                        </div>
                      </TableCell>
                      <TableCell className="whitespace-normal">
                        <Adapters adapters={row.adapters} />
                        {stale && (
                          <div className="mt-1 text-xs">
                            данные {formatAge(row.reported_at, now)}
                          </div>
                        )}
                      </TableCell>
                    </TableRow>
                  )
                })}
              </TableBody>
            </Table>
          </div>
        </>
      )}
    </>
  )
}

function Adapters({ adapters }: { adapters: NetAdapter[] }) {
  if (!adapters.length) {
    return <span className="text-muted-foreground">нет подключённых адаптеров с IPv4</span>
  }
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
      {adapters.map((adapter, index) => (
        <div key={index} className="contents">
          <dt className="text-muted-foreground">{adapter.adapter || "Адаптер"}</dt>
          <dd className="font-mono tabular">
            {adapter.address}
            {adapter.mask && ` / ${adapter.mask}`}
            <span className="text-muted-foreground"> → </span>
            {adapter.gateway ?? <span className="text-muted-foreground">шлюза нет</span>}
          </dd>
        </div>
      ))}
    </dl>
  )
}
