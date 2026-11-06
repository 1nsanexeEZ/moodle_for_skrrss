import {
  CircleCheckIcon,
  InfoIcon,
  Loader2Icon,
  OctagonXIcon,
  TriangleAlertIcon,
} from "lucide-react"
import { useTheme } from "@/components/theme-provider"
import { Toaster as Sonner, type ToasterProps } from "sonner"

/** Уведомления — «ночные» плашки с бирюзовой отметкой, как фирменная панель. */
const Toaster = ({ ...props }: ToasterProps) => {
  const { resolvedTheme } = useTheme()

  return (
    <Sonner
      theme={resolvedTheme}
      className="toaster group"
      icons={{
        success: (
          <span className="flex size-[22px] items-center justify-center rounded-full bg-aurora-mint text-aurora-mint-foreground">
            <CircleCheckIcon className="size-3.5" />
          </span>
        ),
        info: <InfoIcon className="size-4 text-aurora-mint" />,
        warning: <TriangleAlertIcon className="size-4 text-warning" />,
        error: <OctagonXIcon className="size-4 text-grade-2" />,
        loading: <Loader2Icon className="size-4 animate-spin text-aurora-mint" />,
      }}
      toastOptions={{
        classNames: {
          toast: "toast-pop gap-2.5! rounded-xl! shadow-pop!",
          title: "font-medium!",
          description: "text-on-night-muted!",
          icon: "m-0! size-[22px]! justify-center!",
        },
      }}
      style={
        {
          "--normal-bg": "var(--brand-night)",
          "--normal-text": "var(--on-night)",
          "--normal-border": "oklch(1 0 0 / 10%)",
          "--border-radius": "var(--radius)",
        } as React.CSSProperties
      }
      {...props}
    />
  )
}

export { Toaster }
