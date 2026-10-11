import { Check, type LucideIcon } from "lucide-react"

import { PageHeader } from "@/components/PageHeader"

type ComingSoonPageProps = {
  icon: LucideIcon
  title: string
  description: string
  features: string[]
}

export function ComingSoonPage({ icon: Icon, title, description, features }: ComingSoonPageProps) {
  return (
    <>
      <PageHeader title={title} />
      <div className="mx-auto max-w-2xl rounded-3xl border bg-card p-8 text-center shadow-xs sm:p-12">
        <div className="mx-auto flex size-16 items-center justify-center rounded-3xl bg-accent text-accent-foreground">
          <Icon className="size-8" />
        </div>
        <div className="mx-auto mt-6 w-fit rounded-full bg-muted px-3 py-1 text-xs font-medium text-muted-foreground">
          Раздел в разработке
        </div>
        <h2 className="mt-3 text-xl font-semibold">{description}</h2>
        <ul className="mx-auto mt-6 max-w-md space-y-2.5 text-left text-sm">
          {features.map((feature) => (
            <li key={feature} className="flex gap-2.5">
              <Check className="mt-0.5 size-4 shrink-0 text-success" />
              <span>{feature}</span>
            </li>
          ))}
        </ul>
      </div>
    </>
  )
}
