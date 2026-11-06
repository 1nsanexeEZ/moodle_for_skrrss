import {
  ClipboardList,
  Clock,
  Ellipsis,
  ListChecks,
  MonitorPlay,
  Pencil,
  Play,
  Plus,
  Trash2,
} from "lucide-react"
import { useState } from "react"
import { Link, useNavigate } from "react-router"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/ConfirmDialog"
import { EmptyState } from "@/components/EmptyState"
import { PageHeader } from "@/components/PageHeader"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { Skeleton } from "@/components/ui/skeleton"
import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { useLabCatalog } from "@/features/labs/api"
import { errorText } from "@/lib/api/client"
import { formatDate, pluralize } from "@/lib/format"
import { cn } from "@/lib/utils"

import { useDeleteTest, useTests, type TestListItem } from "./api"
import { LaunchDialog } from "./LaunchDialog"
import { formatDuration, TEST_STATUS_LABELS, TEST_STATUS_STYLES } from "./shared"

const QUESTION_FORMS = ["вопрос", "вопроса", "вопросов"] as const

function TestRow({
  test,
  onLaunch,
  onDelete,
}: {
  test: TestListItem
  onLaunch: () => void
  onDelete: () => void
}) {
  const canLaunch = test.status === "published" && test.question_count > 0
  const { data: labs } = useLabCatalog()
  const labTitle = labs?.find((lab) => lab.key === test.lab_key)?.title
  return (
    <div className="group relative flex items-center gap-4 rounded-2xl border bg-card p-4 shadow-xs transition-all hover:shadow-md sm:p-5">
      <Link
        to={`/tests/${test.id}`}
        className="absolute inset-0 rounded-2xl"
        aria-label={test.title}
      />
      <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-foreground">
        <ClipboardList className="size-5" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <h3 className="truncate font-semibold">{test.title}</h3>
          <span
            className={cn(
              "rounded-full px-2 py-0.5 text-[11px] font-medium",
              TEST_STATUS_STYLES[test.status],
            )}
          >
            {TEST_STATUS_LABELS[test.status]}
          </span>
          {test.lab_key && (
            <span className="rounded-full bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary">
              Допуск к {labTitle ?? test.lab_key}
            </span>
          )}
        </div>
        <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
          <span className="flex items-center gap-1">
            <ListChecks className="size-3.5" />
            {pluralize(test.question_count, QUESTION_FORMS)}
          </span>
          <span className="flex items-center gap-1">
            <Clock className="size-3.5" />
            {formatDuration(test.time_limit_sec)}
          </span>
          <span>Создан {formatDate(test.created_at)}</span>
        </div>
      </div>
      <div className="relative z-10 flex items-center gap-1">
        <Button
          size="sm"
          variant={canLaunch ? "default" : "outline"}
          disabled={!canLaunch}
          onClick={onLaunch}
          className="hidden sm:inline-flex"
        >
          <Play />
          Запустить
        </Button>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label="Действия">
              <Ellipsis />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem onSelect={onLaunch} disabled={!canLaunch}>
              <Play />
              Запустить для группы
            </DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link to={`/tests/${test.id}`}>
                <Pencil />
                Редактировать
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem variant="destructive" onSelect={onDelete}>
              <Trash2 />
              Удалить
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </div>
  )
}

export function TestsPage() {
  const { data: tests, isPending } = useTests()
  const deleteTest = useDeleteTest()
  const navigate = useNavigate()
  const [launching, setLaunching] = useState<TestListItem>()
  const [deleting, setDeleting] = useState<TestListItem>()
  const { discipline } = useDiscipline()

  return (
    <>
      <PageHeader
        title="Тесты"
        tag={<DisciplineTag discipline={discipline} />}
        description={
          tests?.length
            ? pluralize(tests.length, ["тест", "теста", "тестов"])
            : "Создавайте тесты, запускайте их для групп и следите за ходом в реальном времени"
        }
        actions={
          <div className="flex gap-2">
            <Button variant="outline" asChild>
              <Link to="/tests/sessions">
                <MonitorPlay />
                Запуски
              </Link>
            </Button>
            <Button onClick={() => navigate("/tests/new")}>
              <Plus />
              Новый тест
            </Button>
          </div>
        }
      />

      {isPending ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }, (_, i) => (
            <Skeleton key={i} className="h-20 rounded-2xl" />
          ))}
        </div>
      ) : !tests?.length ? (
        <EmptyState
          icon={ClipboardList}
          title="Пока нет ни одного теста"
          description="Соберите тест из вопросов с выбором ответа, текстом или числом. Проверку и оценку 2–5 посчитает сервер."
          actions={
            <Button onClick={() => navigate("/tests/new")}>
              <Plus />
              Создать первый тест
            </Button>
          }
        />
      ) : (
        <div className="space-y-3">
          {tests.map((test) => (
            <TestRow
              key={test.id}
              test={test}
              onLaunch={() => setLaunching(test)}
              onDelete={() => setDeleting(test)}
            />
          ))}
        </div>
      )}

      <LaunchDialog
        test={launching}
        open={!!launching}
        onOpenChange={(open) => !open && setLaunching(undefined)}
      />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(open) => !open && setDeleting(undefined)}
        title={`Удалить тест «${deleting?.title ?? ""}»?`}
        description="Тест, его вопросы и все запуски будут удалены. Выставленные за него оценки останутся в журнале. Это действие нельзя отменить."
        confirmLabel="Удалить"
        destructive
        pending={deleteTest.isPending}
        onConfirm={() =>
          deleting &&
          deleteTest.mutate(deleting.id, {
            onSuccess: () => {
              toast.success("Тест удалён")
              setDeleting(undefined)
            },
            onError: (error) => toast.error(errorText(error)),
          })
        }
      />
    </>
  )
}
