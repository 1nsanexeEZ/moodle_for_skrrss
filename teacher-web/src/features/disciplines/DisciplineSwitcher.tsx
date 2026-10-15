import { ChevronsUpDown } from "lucide-react"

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

/** Переключатель глобального режима дисциплины в боковом меню. */
export function DisciplineSwitcher() {
  const { discipline, setDiscipline } = useDiscipline()
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="outline"
          className="h-auto w-full justify-between py-2"
          aria-label="Сменить дисциплину"
        >
          <span className="flex flex-col items-start leading-tight">
            <span className="text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
              Дисциплина
            </span>
            <span className="text-sm font-semibold">{DISCIPLINES[discipline].title}</span>
          </span>
          <ChevronsUpDown className="size-4 opacity-60" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-56">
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
