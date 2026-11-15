import { useQuery } from "@tanstack/react-query"
import { CalendarRange, LoaderCircle, Play } from "lucide-react"
import { useMemo, useState } from "react"
import { useNavigate } from "react-router"
import { toast } from "sonner"

import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { Button } from "@/components/ui/button"
import { useGroups } from "@/features/groups/api"
import { labKeys, useLabGroupStudents, type Lab } from "@/features/labs/api"
import { HINT_MODES, type HintMode } from "@/features/labs/hintModes"
import { testKeys, type TestListItem } from "@/features/tests/api"
import { api, errorText, unwrap } from "@/lib/api/client"
import { pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import { evenSeating, shortTitle, useCreateLesson, type LessonCreate, type Seating } from "./api"
import { SeatingEditor } from "./SeatingEditor"

const SELECT =
  "h-9 w-full rounded-lg border bg-background px-3 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"

/** ПРЗ — по спутниковым модемам: РМ и тесты берутся из СКРРСС, какой бы режим ни был выбран. */
function useRmCatalog() {
  return useQuery({
    queryKey: labKeys.catalog("skrrss"),
    queryFn: () =>
      unwrap(api.GET("/api/labs/catalog", { params: { query: { discipline: "skrrss" } } })),
  })
}

function useRmTests() {
  return useQuery({
    queryKey: testKeys.list("skrrss"),
    queryFn: () => unwrap(api.GET("/api/tests", { params: { query: { discipline: "skrrss" } } })),
  })
}

/** Тест по РМ по умолчанию: «РМ № N… проверка знаний», иначе другой тест РМ, иначе тест-допуск. */
function defaultTest(lab: Lab, tests: TestListItem[]): number | undefined {
  const published = tests.filter((test) => test.status === "published")
  const prefix = shortTitle(lab.title)
  const ofRm = published.filter((test) => test.title.startsWith(prefix))
  return (
    ofRm.find((test) => test.title.toLowerCase().includes("проверка знаний"))?.id ??
    ofRm[0]?.id ??
    published.find((test) => test.lab_key === lab.key)?.id
  )
}

export function LessonPlanPage() {
  const navigate = useNavigate()
  const { data: groups } = useGroups()
  const { data: catalog, isPending: catalogPending } = useRmCatalog()
  const { data: tests } = useRmTests()
  const rmLabs = useMemo(
    () =>
      (catalog ?? []).filter(
        (lab) => lab.setup === "modems" && lab.integration_status !== "planned",
      ),
    [catalog],
  )
  const [groupId, setGroupId] = useState<number>()
  const { data: students } = useLabGroupStudents(groupId)
  const [hintMode, setHintMode] = useState<HintMode>("training")
  const [excluded, setExcluded] = useState<string[]>([])
  const [chosenTests, setChosenTests] = useState<Record<string, number | null>>({})
  const [seating, setSeating] = useState<Seating>()
  const createLesson = useCreateLesson()

  const rms = rmLabs.filter((lab) => !excluded.includes(lab.key))
  const testOf = (lab: Lab) =>
    lab.key in chosenTests ? chosenTests[lab.key] : defaultTest(lab, tests ?? [])
  const publishedTests = (tests ?? []).filter((test) => test.status === "published")
  // Пока преподаватель не трогал рассадку — вся группа поровну по выбранным РМ.
  const currentSeating =
    seating ??
    evenSeating(
      rms.map((lab) => lab.key),
      (students ?? []).map((student) => student.id),
    )
  const seatingFor = (keys: string[]) =>
    Object.fromEntries(keys.map((key) => [key, currentSeating[key] ?? []]))
  const seatedCount = rms.reduce((sum, lab) => sum + (currentSeating[lab.key]?.length ?? 0), 0)

  function toggleRm(key: string) {
    setExcluded((current) =>
      current.includes(key) ? current.filter((item) => item !== key) : [...current, key],
    )
    setSeating(undefined)
  }

  function submit() {
    if (groupId === undefined) return
    const keys = rms.map((lab) => lab.key)
    const testIds = Object.fromEntries(
      rms.flatMap((lab) => {
        const id = testOf(lab)
        return id ? [[lab.key, id]] : []
      }),
    )
    createLesson.mutate(
      {
        group_id: groupId,
        hint_mode: hintMode,
        lab_keys: keys as LessonCreate["lab_keys"],
        test_ids: testIds,
        seating: seatingFor(keys),
      },
      {
        onSuccess: (lesson) => {
          toast.success("ПРЗ запланировано")
          navigate(`/plans/${lesson.id}`)
        },
        onError: (error) => toast.error(errorText(error)),
      },
    )
  }

  if (catalogPending) return <InlineLoader />

  return (
    <>
      <PageHeader
        back={{ to: "/plans", label: "К ПРЗ" }}
        title="Новое ПРЗ"
        description="Курсанты рассаживаются по РМ, пишут тест по своему РМ и работают на нём. Затем меняются: с РМ № 1 на № 2, с № 2 на № 3, с № 3 на № 1."
      />

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_380px]">
        <section className="space-y-5 rounded-2xl bg-card p-5 shadow-card">
          <div>
            <h2 className="text-sm font-semibold">Группа</h2>
            <select
              className={cn(SELECT, "mt-2 max-w-sm")}
              value={groupId ?? ""}
              onChange={(event) => {
                setGroupId(event.target.value ? Number(event.target.value) : undefined)
                setSeating(undefined)
              }}
              aria-label="Группа"
            >
              <option value="">Выберите группу</option>
              {groups?.map((group) => (
                <option key={group.id} value={group.id}>
                  Группа {group.name} ·{" "}
                  {pluralize(group.student_count, ["студент", "студента", "студентов"])}
                </option>
              ))}
            </select>
          </div>

          <div>
            <h2 className="text-sm font-semibold">Рассадка первой смены</h2>
            {groupId === undefined ? (
              <p className="mt-2 text-sm text-muted-foreground">
                Выберите группу — здесь появятся её курсанты.
              </p>
            ) : !students ? (
              <InlineLoader />
            ) : !students.length ? (
              <p className="mt-2 text-sm text-muted-foreground">В группе нет курсантов.</p>
            ) : (
              <div className="mt-2">
                <SeatingEditor
                  rms={rms.map((lab) => ({ key: lab.key, short: shortTitle(lab.title) }))}
                  students={students}
                  seating={seatingFor(rms.map((lab) => lab.key))}
                  onChange={setSeating}
                />
              </div>
            )}
          </div>
        </section>

        <aside className="space-y-4">
          <section className="rounded-2xl bg-card p-4 shadow-card">
            <h2 className="text-sm font-semibold">РМ и тесты по ним</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Порядок РМ — порядок смены мест. Тест по РМ получат только курсанты этого РМ.
            </p>
            <ul className="mt-3 space-y-3">
              {rmLabs.map((lab) => {
                const included = !excluded.includes(lab.key)
                return (
                  <li key={lab.key} className="space-y-1.5">
                    <label className="flex items-start gap-2 text-sm">
                      <input
                        type="checkbox"
                        className="mt-1 accent-primary"
                        checked={included}
                        onChange={() => toggleRm(lab.key)}
                      />
                      <span className="min-w-0">
                        <span className="block font-medium">{shortTitle(lab.title)}</span>
                        <span className="block text-xs text-muted-foreground">{lab.title}</span>
                      </span>
                    </label>
                    {included && (
                      <select
                        className={cn(SELECT, "h-8 text-xs")}
                        value={testOf(lab) ?? ""}
                        onChange={(event) =>
                          setChosenTests((current) => ({
                            ...current,
                            [lab.key]: event.target.value ? Number(event.target.value) : null,
                          }))
                        }
                        aria-label={`Тест по ${shortTitle(lab.title)}`}
                      >
                        <option value="">Без тестирования</option>
                        {publishedTests.map((test) => (
                          <option key={test.id} value={test.id}>
                            {test.title}
                          </option>
                        ))}
                      </select>
                    )}
                  </li>
                )
              })}
            </ul>
          </section>

          <section className="rounded-2xl bg-card p-4 shadow-card">
            <h2 className="text-sm font-semibold">Режим подсказок</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              По умолчанию для запусков РМ. Его можно сменить при запуске и прямо во время работы.
            </p>
            <div className="mt-3 space-y-2">
              {HINT_MODES.map((mode) => (
                <label key={mode.value} className="flex items-start gap-2 text-sm">
                  <input
                    type="radio"
                    name="hint-mode"
                    className="mt-1 accent-primary"
                    checked={hintMode === mode.value}
                    onChange={() => setHintMode(mode.value)}
                  />
                  <span>
                    <span className="block font-medium">{mode.label}</span>
                    <span className="block text-xs text-muted-foreground">{mode.description}</span>
                  </span>
                </label>
              ))}
            </div>
          </section>

          <Button
            className="w-full"
            disabled={
              groupId === undefined || rms.length < 2 || !seatedCount || createLesson.isPending
            }
            onClick={submit}
          >
            {createLesson.isPending ? <LoaderCircle className="animate-spin" /> : <Play />}
            Начать ПРЗ
          </Button>
          {rms.length < 2 && (
            <p className="flex items-center gap-1.5 text-xs text-warning">
              <CalendarRange className="size-3.5" />В ПРЗ нужно хотя бы два РМ.
            </p>
          )}
        </aside>
      </div>
    </>
  )
}
