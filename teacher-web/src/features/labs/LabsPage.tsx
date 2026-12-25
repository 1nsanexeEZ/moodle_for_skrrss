import { Activity, ClipboardCheck, FlaskConical, Hourglass, Play, Radio, Users } from "lucide-react"
import { useState } from "react"
import { Link, useNavigate } from "react-router"

import { EmptyState } from "@/components/EmptyState"
import { PageHeader } from "@/components/PageHeader"
import { RowChevron } from "@/components/RowChevron"
import { InlineLoader } from "@/components/StatusScreens"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { formatDateTime, pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useLabCatalog, useLabLaunches, type Lab } from "./api"
import { LabLaunchDialog } from "./LabLaunchDialog"
import { LabsBoard } from "./LabsBoard"
import { INTEGRATION_LABELS } from "./labViews"
import { SoloLabLaunchDialog } from "./SoloLabLaunchDialog"
import { SOLO_TRAINING_LABEL, supportsSoloTraining } from "./soloTraining"

export function LabsPage() {
  const { discipline } = useDiscipline()
  const { data: catalog, isPending: catalogPending } = useLabCatalog()
  const { data: launches, isPending: launchesPending } = useLabLaunches()
  const [selectedLab, setSelectedLab] = useState<Lab>()
  const [soloLabKey, setSoloLabKey] = useState<Lab["key"]>()
  const soloLab = catalog?.find((lab) => lab.key === soloLabKey)
  const navigate = useNavigate()

  return (
    <>
      <PageHeader
        title="Рабочие места"
        tag={<DisciplineTag discipline={discipline} />}
        description="К РМ допускаются обучающиеся, сдавшие его тест-допуск на 3 и выше. Запускайте РМ для пар и следите за ходом работы."
      />

      <LabsBoard />

      <section className="mb-10">
        <div className="mb-4 flex items-center gap-2">
          <FlaskConical className="size-4 text-primary" />
          <h2 className="font-semibold">Каталог рабочих мест</h2>
        </div>
        {catalogPending ? (
          <InlineLoader />
        ) : !catalog?.length ? (
          <EmptyState
            icon={FlaskConical}
            title="Рабочих мест пока нет"
            description="Каталог рабочих мест появится здесь."
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {catalog.map((lab) => (
              <article
                key={lab.key}
                className="flex lift flex-col overflow-hidden rounded-2xl bg-card shadow-card"
              >
                {/* Растягивается на всю высоту: кнопки в соседних карточках на одном уровне. */}
                <div className="flex flex-1 gap-4 p-5">
                  <span className="flex size-12 shrink-0 items-center justify-center rounded-2xl bg-primary/10 text-primary">
                    <FlaskConical className="size-6" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-semibold">{lab.title}</h3>
                      <DisciplineTag discipline={lab.discipline} />
                      <Badge variant="secondary">
                        {INTEGRATION_LABELS[lab.integration_status]}
                      </Badge>
                    </div>
                    <p className="mt-2 text-sm leading-6 text-muted-foreground">
                      {lab.description}
                    </p>
                    <p className="mt-3 flex items-center gap-2 text-xs text-muted-foreground">
                      <Radio className="size-3.5" />
                      Оборудование: {lab.equipment}
                    </p>
                    <p
                      className={cn(
                        "mt-1.5 flex items-center gap-2 text-xs",
                        lab.admission_tests.length ? "text-muted-foreground" : "text-warning",
                      )}
                    >
                      <ClipboardCheck className="size-3.5 shrink-0" />
                      {lab.admission_tests.length ? (
                        <span>
                          Тест-допуск:{" "}
                          {lab.admission_tests.map((test, index) => (
                            <span key={test.id}>
                              {index > 0 && ", "}
                              <Link
                                to={`/tests/${test.id}`}
                                className="underline-offset-2 hover:underline"
                              >
                                «{test.title}»
                              </Link>
                              {test.status !== "published" && " (не опубликован)"}
                            </span>
                          ))}
                        </span>
                      ) : (
                        "Тест-допуск не назначен — к РМ допускаются все"
                      )}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap justify-end gap-2 border-t bg-muted/20 px-5 py-3">
                  {supportsSoloTraining(lab) && (
                    <Button variant="outline" onClick={() => setSoloLabKey(lab.key)}>
                      {SOLO_TRAINING_LABEL}
                    </Button>
                  )}
                  {lab.integration_status === "planned" ? (
                    <Button variant="outline" disabled>
                      <Hourglass />
                      Скоро
                    </Button>
                  ) : (
                    <Button
                      onClick={() =>
                        lab.setup === "modems"
                          ? navigate(`/labs/setup/${lab.key}`)
                          : setSelectedLab(lab)
                      }
                    >
                      <Play />
                      Настроить запуск
                    </Button>
                  )}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section>
        <div className="mb-4 flex items-center gap-2">
          <Activity className="size-4 text-primary" />
          <h2 className="font-semibold">Запуски</h2>
          {launches?.length ? <Badge variant="secondary">{launches.length}</Badge> : null}
        </div>
        {launchesPending ? (
          <InlineLoader />
        ) : !launches?.length ? (
          <EmptyState
            icon={Users}
            title="Запусков пока нет"
            description="После формирования пар запустите РМ — его состояние появится здесь."
          />
        ) : (
          <div className="space-y-2">
            {launches.map((launch) => {
              const active = launch.status === "active"
              const connected = launch.pairs.filter((pair) => pair.status === "monitoring").length
              return (
                <Link
                  key={launch.id}
                  to={`/labs/launches/${launch.id}`}
                  className="group flex lift items-center gap-4 rounded-2xl bg-card p-4 shadow-card"
                >
                  <span
                    className={cn(
                      "flex size-10 shrink-0 items-center justify-center rounded-xl",
                      active ? "bg-success/12 text-success" : "bg-muted text-muted-foreground",
                    )}
                  >
                    <Radio className={cn("size-5", active && "animate-pulse")} />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-semibold">{launch.lab_title}</span>
                    <span className="mt-0.5 block text-xs text-muted-foreground">
                      Группа {launch.group_name} · {formatDateTime(launch.started_at)}
                    </span>
                  </span>
                  <span className="hidden text-right sm:block">
                    <span className="block text-sm font-medium">
                      {launch.solo
                        ? SOLO_TRAINING_LABEL
                        : pluralize(launch.pairs.length, ["пара", "пары", "пар"])}
                    </span>
                    <span className="text-xs text-muted-foreground">{connected} на связи</span>
                  </span>
                  <Badge
                    className={cn(
                      active && "bg-success/12 text-success ring-1 ring-success/25 ring-inset",
                    )}
                    variant={active ? "secondary" : "outline"}
                  >
                    {active ? "Идёт" : "Завершён"}
                  </Badge>
                  <RowChevron className="-ml-2" />
                </Link>
              )
            })}
          </div>
        )}
      </section>

      <LabLaunchDialog
        lab={selectedLab}
        open={!!selectedLab}
        onOpenChange={(open) => !open && setSelectedLab(undefined)}
      />
      {soloLab && <SoloLabLaunchDialog lab={soloLab} onClose={() => setSoloLabKey(undefined)} />}
    </>
  )
}
