import { ChevronRight, FlaskConical } from "lucide-react"

import { AuthLayout } from "@/features/auth/AuthLayout"

import { DISCIPLINE_KEYS, DISCIPLINES, type DisciplineKey } from "./disciplines"

export function DisciplinePickerPage({
  onSelect,
}: {
  onSelect: (discipline: DisciplineKey) => void
}) {
  return (
    <AuthLayout>
      <div className="mb-8 space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight">Выберите дисциплину</h1>
        <p className="text-sm text-muted-foreground">
          Тесты, практические занятия и мониторинг работают в режиме одной дисциплины. Режим можно
          переключить в боковом меню.
        </p>
      </div>

      <div className="space-y-3">
        {DISCIPLINE_KEYS.map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => onSelect(key)}
            className="group flex w-full lift items-center gap-4 rounded-2xl bg-card p-4 text-left shadow-card"
          >
            <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <FlaskConical className="size-5" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block font-semibold">{DISCIPLINES[key].title}</span>
              <span className="mt-0.5 block text-xs text-muted-foreground">
                {DISCIPLINES[key].subtitle}
              </span>
            </span>
            <ChevronRight className="size-4 text-muted-foreground transition-[color,translate] duration-200 ease-soft group-hover:text-primary motion-safe:group-hover:translate-x-0.5" />
          </button>
        ))}
      </div>
    </AuthLayout>
  )
}
