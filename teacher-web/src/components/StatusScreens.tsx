import { LoaderCircle, RefreshCw, ServerCrash } from "lucide-react"

import { AuthorsCredit } from "@/components/AuthorsCredit"
import { LogoMark } from "@/components/Logo"
import { Button } from "@/components/ui/button"

export function FullscreenLoader() {
  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-4">
      <LogoMark className="size-12 animate-pulse" />
      <LoaderCircle className="size-5 animate-spin text-muted-foreground" />
    </div>
  )
}

export function ServerUnavailable({ onRetry }: { onRetry: () => void }) {
  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-6 p-6 text-center">
      <div className="flex size-14 items-center justify-center rounded-2xl bg-destructive/10 text-destructive">
        <ServerCrash className="size-7" />
      </div>
      <div className="space-y-2">
        <h1 className="text-xl font-semibold">Сервер Heimdall недоступен</h1>
        <p className="max-w-md text-sm text-muted-foreground">
          Проверьте, что программа Heimdall Server запущена на этом компьютере, и попробуйте ещё
          раз.
        </p>
      </div>
      <Button onClick={onRetry}>
        <RefreshCw />
        Повторить
      </Button>
      <AuthorsCredit className="absolute bottom-6" />
    </div>
  )
}

export function InlineLoader() {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
      <LoaderCircle className="size-4 animate-spin" />
      Загрузка…
    </div>
  )
}
