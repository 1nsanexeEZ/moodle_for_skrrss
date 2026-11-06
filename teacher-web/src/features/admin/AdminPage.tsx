import { Download, LoaderCircle, ShieldCheck, Upload } from "lucide-react"
import { useRef, useState } from "react"
import { Navigate, useNavigate } from "react-router"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/ConfirmDialog"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { Button } from "@/components/ui/button"
import { useMe } from "@/features/auth/api"
import { errorText } from "@/lib/api/client"
import { pluralize } from "@/lib/format"

import { downloadBackup, useImportBackup, useSetAdmin, useTeachers } from "./api"

function Card({
  title,
  description,
  children,
}: {
  title: string
  description: React.ReactNode
  children: React.ReactNode
}) {
  return (
    <section className="grid gap-6 rounded-2xl border bg-card p-6 shadow-xs md:grid-cols-[260px_minmax(0,1fr)]">
      <div>
        <h2 className="font-semibold">{title}</h2>
        <div className="mt-1 text-sm text-muted-foreground">{description}</div>
      </div>
      <div>{children}</div>
    </section>
  )
}

function BackupCard() {
  const navigate = useNavigate()
  const importBackup = useImportBackup()
  const input = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File>()
  const [downloading, setDownloading] = useState(false)

  async function download() {
    setDownloading(true)
    try {
      await downloadBackup()
    } catch (error) {
      toast.error(errorText(error))
    } finally {
      setDownloading(false)
    }
  }

  function restore() {
    if (!file) return
    importBackup.mutate(file, {
      onSuccess: (result) => {
        setFile(undefined)
        toast.success(
          `Копия загружена: ${pluralize(result.total_rows, ["запись", "записи", "записей"])}. Войдите заново.`,
        )
        navigate("/login", { replace: true })
      },
      onError: (error) => {
        setFile(undefined)
        toast.error(errorText(error))
      },
    })
  }

  return (
    <Card
      title="Резервная копия"
      description={
        <>
          Вся база сервера одним JSON-файлом: преподаватели с паролями, группы, студенты, оценки,
          тесты и попытки, модемы и практические занятия. Файл можно перенести на другой сервер
          Heimdall той же версии.
        </>
      }
    >
      <div className="space-y-4">
        <div>
          <Button onClick={() => void download()} disabled={downloading}>
            {downloading ? <LoaderCircle className="animate-spin" /> : <Download />}
            Скачать копию
          </Button>
        </div>
        <div className="rounded-xl bg-muted/40 p-4 text-sm">
          <p>
            <span className="font-medium">Загрузить копию</span> — заменить <b>все</b> данные этого
            сервера данными из файла. Текущие данные пропадут, поэтому сначала скачайте их копию.
            После загрузки все входят заново — логинами и паролями из файла.
          </p>
          <input
            ref={input}
            type="file"
            accept=".json,application/json"
            className="hidden"
            onChange={(event) => {
              setFile(event.target.files?.[0])
              event.target.value = ""
            }}
          />
          <Button
            variant="outline"
            className="mt-3"
            disabled={importBackup.isPending}
            onClick={() => input.current?.click()}
          >
            {importBackup.isPending ? <LoaderCircle className="animate-spin" /> : <Upload />}
            Загрузить копию…
          </Button>
        </div>
      </div>
      <ConfirmDialog
        open={file !== undefined}
        onOpenChange={(open) => !open && setFile(undefined)}
        title="Заменить все данные сервера?"
        description={
          <>
            Данные сервера заменятся содержимым файла «{file?.name}». Отменить это нельзя. Если файл
            не подойдёт, сервер ничего не поменяет.
          </>
        }
        confirmLabel="Заменить данные"
        destructive
        pending={importBackup.isPending}
        onConfirm={restore}
      />
    </Card>
  )
}

function AdminsCard() {
  const { data: me } = useMe()
  const { data: teachers, isPending } = useTeachers()
  const setAdmin = useSetAdmin()

  return (
    <Card
      title="Администраторы"
      description="Администратор скачивает и загружает резервную копию и назначает других администраторов. Первый аккаунт сервера — администратор."
    >
      {isPending ? (
        <InlineLoader />
      ) : (
        <ul className="divide-y rounded-xl border">
          {teachers?.map((teacher) => (
            <li key={teacher.id} className="flex items-center gap-3 px-4 py-2.5 text-sm">
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">
                  {teacher.full_name}
                  {teacher.id === me?.id && (
                    <span className="ml-1.5 text-muted-foreground">(вы)</span>
                  )}
                </span>
                <span className="block truncate font-mono text-xs text-muted-foreground">
                  {teacher.login}
                </span>
              </span>
              {teacher.is_admin && (
                <span className="flex items-center gap-1 rounded-full bg-primary/12 px-2 py-0.5 text-xs font-semibold text-primary">
                  <ShieldCheck className="size-3.5" />
                  админ
                </span>
              )}
              <Button
                variant="ghost"
                size="sm"
                disabled={setAdmin.isPending}
                onClick={() =>
                  setAdmin.mutate(
                    { id: teacher.id, isAdmin: !teacher.is_admin },
                    { onError: (error) => toast.error(errorText(error)) },
                  )
                }
              >
                {teacher.is_admin ? "Снять права" : "Сделать админом"}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

export function AdminPage() {
  const { data: me, isPending } = useMe()
  if (isPending) return <InlineLoader />
  if (!me?.is_admin) return <Navigate to="/" replace />
  return (
    <>
      <PageHeader title="Администрирование" description="Резервная копия сервера и права." />
      <div className="space-y-5">
        <BackupCard />
        <AdminsCard />
      </div>
    </>
  )
}
