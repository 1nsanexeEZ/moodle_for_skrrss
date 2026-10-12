import { ArrowLeft, Printer } from "lucide-react"
import { Link, useParams } from "react-router"

import { LogoMark } from "@/components/Logo"
import { InlineLoader } from "@/components/StatusScreens"
import { Button } from "@/components/ui/button"
import { useGroup, useGroupStudents } from "@/features/groups/api"
import { AUTHORS_LINE } from "@/lib/authors"
import { pluralize } from "@/lib/format"

/** Карточки с кодами для входа: печатаются на A4 и разрезаются по пунктиру. */
export function PrintCodesPage() {
  const groupId = Number(useParams().groupId)
  const group = useGroup(groupId)
  const students = useGroupStudents(groupId)

  if (group.isPending || students.isPending) return <InlineLoader />
  if (group.isError || students.isError) {
    return <p className="p-8 text-destructive">Не удалось загрузить группу</p>
  }

  return (
    <div className="min-h-svh bg-muted/40 print:bg-white">
      <style>{`@page { size: A4; margin: 10mm; }`}</style>
      <header className="sticky top-0 z-10 border-b bg-background print:hidden">
        <div className="mx-auto flex max-w-4xl items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="icon" asChild>
              <Link to={`/groups/${groupId}`} aria-label="Назад к группе">
                <ArrowLeft />
              </Link>
            </Button>
            <div>
              <h1 className="font-semibold">Карточки с кодами — группа {group.data.name}</h1>
              <p className="text-xs text-muted-foreground">
                {pluralize(students.data.length, ["карточка", "карточки", "карточек"])} · печатайте
                на A4 и разрежьте по пунктиру
              </p>
            </div>
          </div>
          <Button onClick={() => window.print()}>
            <Printer />
            Печать
          </Button>
        </div>
      </header>

      <main className="mx-auto max-w-4xl p-6 print:max-w-none print:p-0">
        <div className="grid grid-cols-2 bg-background shadow-sm print:shadow-none">
          {students.data.map((student) => (
            <article
              key={student.id}
              className="flex break-inside-avoid flex-col gap-3 border border-dashed border-zinc-300 p-5 text-zinc-900"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <LogoMark className="size-6" />
                  <span className="text-sm font-semibold">Heimdall</span>
                </div>
                <span className="text-xs text-zinc-500">Группа {group.data.name}</span>
              </div>
              <div className="text-base leading-snug font-semibold">{student.full_name}</div>
              <div>
                <div className="mb-1 text-[10px] font-medium tracking-wider text-zinc-500 uppercase">
                  Код для входа
                </div>
                <div className="flex gap-1.5">
                  {student.code.split("").map((char, i) => (
                    <span
                      key={i}
                      className="flex h-11 w-9 items-center justify-center rounded-md border-2 border-zinc-800 font-mono text-2xl font-bold"
                    >
                      {char}
                    </span>
                  ))}
                </div>
              </div>
              <ol className="list-inside list-decimal space-y-0.5 text-[11px] leading-snug text-zinc-600">
                <li>Запустите Heimdall Student</li>
                <li>Выберите группу {group.data.name} и свою фамилию</li>
                <li>Введите код. Никому его не показывайте</li>
              </ol>
              <div className="mt-auto border-t border-zinc-200 pt-2 text-[9px] text-zinc-400">
                {AUTHORS_LINE}
              </div>
            </article>
          ))}
        </div>
      </main>
    </div>
  )
}
