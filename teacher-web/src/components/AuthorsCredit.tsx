import { AUTHORS, APP_NAME, APP_RELEASE_DATE, APP_VERSION } from "@/lib/authors"
import { cn } from "@/lib/utils"

/** Подпись создателей платформы — показывается на каждой странице. */
export function AuthorsCredit({ className }: { className?: string }) {
  return (
    <p className={cn("text-xs text-muted-foreground", className)}>
      {APP_NAME} {APP_VERSION} от {APP_RELEASE_DATE} · Разработано:{" "}
      {AUTHORS.map((author, i) => (
        <span key={author.name}>
          {i > 0 && " & "}
          <span className="font-medium text-foreground/80">{author.name}</span> {author.group}
        </span>
      ))}
    </p>
  )
}
