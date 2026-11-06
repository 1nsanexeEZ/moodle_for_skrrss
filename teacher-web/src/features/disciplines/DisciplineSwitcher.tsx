import { ChevronsUpDown, FlaskConical } from "lucide-react"

import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

import { DISCIPLINE_KEYS, DISCIPLINES, isDisciplineKey } from "./disciplines"
import { useDiscipline } from "./DisciplineProvider"

/** Переключатель дисциплины режима: виден в шапке на всех экранах, на любом размере. */
export function DisciplineSwitcher() {
  const { discipline, setDiscipline } = useDiscipline()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="outline"
          className="h-9 gap-2 rounded-full border-primary/40 bg-primary/5 bg-none px-3 text-primary hover:bg-primary/10"
          aria-label="Сменить дисциплину"
        >
          <FlaskConical className="size-4" />
          <span className="hidden text-xs font-medium text-muted-foreground sm:inline">
            Дисциплина
          </span>
          <span className="font-semibold">{DISCIPLINES[discipline].title}</span>
          <ChevronsUpDown className="size-3.5 opacity-60" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuRadioGroup
          value={discipline}
          onValueChange={(value) => {
            if (isDisciplineKey(value)) setDiscipline(value)
          }}
        >
          {DISCIPLINE_KEYS.map((key) => (
            <DropdownMenuRadioItem key={key} value={key}>
              {DISCIPLINES[key].title} · {DISCIPLINES[key].subtitle}
            </DropdownMenuRadioItem>
          ))}
        </DropdownMenuRadioGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
