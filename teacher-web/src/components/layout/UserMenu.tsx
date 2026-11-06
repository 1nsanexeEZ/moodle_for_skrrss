import { LogOut, Settings } from "lucide-react"
import { useNavigate } from "react-router"

import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { useLogout, useMe } from "@/features/auth/api"
import { initials } from "@/lib/format"

export function UserMenu() {
  const { data: me } = useMe()
  const logout = useLogout()
  const navigate = useNavigate()
  if (!me) return null

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" className="h-9.5 gap-2 rounded-full pr-3 pl-1">
          <span className="flex size-[30px] items-center justify-center rounded-full bg-brand-night text-[11px] font-bold text-aurora-mint">
            {initials(me.full_name)}
          </span>
          <span className="hidden max-w-40 truncate text-sm font-medium md:block">
            {me.full_name}
          </span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        <DropdownMenuLabel className="font-normal">
          <div className="truncate text-sm font-medium">{me.full_name}</div>
          <div className="truncate text-xs text-muted-foreground">Логин: {me.login}</div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate("/settings")}>
          <Settings />
          Настройки
        </DropdownMenuItem>
        <DropdownMenuItem
          variant="destructive"
          onSelect={() => logout.mutate(undefined, { onSettled: () => navigate("/login") })}
        >
          <LogOut />
          Выйти
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
