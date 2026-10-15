import { Menu } from "lucide-react"
import { useState } from "react"
import { Outlet } from "react-router"

import { AuthorsCredit } from "@/components/AuthorsCredit"
import { LogoMark } from "@/components/Logo"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetTitle } from "@/components/ui/sheet"
import { DisciplineSwitcher } from "@/features/disciplines/DisciplineSwitcher"

import { Sidebar, SidebarContent } from "./Sidebar"
import { StudentSearch } from "./StudentSearch"
import { ThemeToggle } from "./ThemeToggle"
import { UserMenu } from "./UserMenu"

export function AppLayout() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false)

  return (
    <div className="min-h-svh">
      <Sidebar />

      <Sheet open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
        <SheetContent side="left" className="w-72 bg-sidebar p-0">
          <SheetTitle className="sr-only">Навигация</SheetTitle>
          <SidebarContent onNavigate={() => setMobileNavOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="flex min-h-svh flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b bg-background/80 px-4 backdrop-blur-md sm:px-6">
          <Button
            variant="ghost"
            size="icon"
            className="lg:hidden"
            onClick={() => setMobileNavOpen(true)}
            aria-label="Открыть меню"
          >
            <Menu />
          </Button>
          <LogoMark className="size-7 lg:hidden" />
          <DisciplineSwitcher />
          <StudentSearch className="hidden sm:block" />
          <div className="ml-auto flex items-center gap-1">
            <ThemeToggle />
            <UserMenu />
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 lg:px-8">
          <Outlet />
        </main>

        <footer className="border-t">
          <div className="mx-auto flex w-full max-w-6xl flex-col items-center justify-between gap-1 px-4 py-4 sm:flex-row sm:px-6 lg:px-8">
            <AuthorsCredit />
            <p className="text-xs text-muted-foreground">© {new Date().getFullYear()} Heimdall</p>
          </div>
        </footer>
      </div>
    </div>
  )
}
