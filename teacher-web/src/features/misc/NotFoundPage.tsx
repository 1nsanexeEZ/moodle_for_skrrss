import { Compass } from "lucide-react"
import { Link } from "react-router"

import { EmptyState } from "@/components/EmptyState"
import { Button } from "@/components/ui/button"

export function NotFoundPage() {
  return (
    <EmptyState
      icon={Compass}
      title="Страница не найдена"
      description="Возможно, её удалили или ссылка устарела."
      actions={
        <Button asChild>
          <Link to="/">На главную</Link>
        </Button>
      }
      className="mt-10"
    />
  )
}
