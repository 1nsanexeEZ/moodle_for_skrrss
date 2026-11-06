import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "@/lib/utils"
import { Slot } from "radix-ui"

const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-lg text-sm font-medium whitespace-nowrap transition-[color,background-color,border-color,box-shadow,translate,filter] duration-150 ease-soft outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:pointer-events-none disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        default:
          "bg-primary bg-linear-to-b from-primary-top to-primary font-semibold text-primary-foreground shadow-primary-glow hover:shadow-primary-glow-hover hover:brightness-105 active:shadow-press active:brightness-95 motion-safe:hover:-translate-y-px motion-safe:active:translate-y-px",
        destructive:
          "bg-destructive text-white shadow-control hover:bg-destructive/90 hover:shadow-control-hover focus-visible:ring-destructive/20 active:shadow-press motion-safe:hover:-translate-y-px motion-safe:active:translate-y-px dark:bg-destructive/60 dark:focus-visible:ring-destructive/40",
        outline:
          "border bg-card bg-linear-to-b from-card to-muted/70 shadow-control hover:border-primary/35 hover:shadow-control-hover active:shadow-none motion-safe:hover:-translate-y-px motion-safe:active:translate-y-px dark:border-input dark:bg-input/30 dark:bg-none dark:hover:border-primary/40 dark:hover:bg-input/50",
        secondary:
          "bg-accent/70 text-accent-foreground hover:bg-accent active:bg-accent/90 motion-safe:hover:-translate-y-px motion-safe:active:translate-y-px",
        ghost:
          "hover:bg-accent hover:text-accent-foreground active:bg-accent/80 dark:hover:bg-accent/50",
        link: "text-primary underline-offset-4 hover:underline",
      },
      size: {
        default: "h-9 px-4 py-2 has-[>svg]:px-3",
        xs: "h-6 gap-1 rounded-md px-2 text-xs has-[>svg]:px-1.5 [&_svg:not([class*='size-'])]:size-3",
        sm: "h-8 gap-1.5 rounded-lg px-3 has-[>svg]:px-2.5",
        lg: "h-10 rounded-lg px-6 has-[>svg]:px-4",
        icon: "size-9",
        "icon-xs": "size-6 rounded-md [&_svg:not([class*='size-'])]:size-3",
        "icon-sm": "size-8",
        "icon-lg": "size-10",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  },
)

function Button({
  className,
  variant = "default",
  size = "default",
  asChild = false,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean
  }) {
  const Comp = asChild ? Slot.Root : "button"

  return (
    <Comp
      data-slot="button"
      data-variant={variant}
      data-size={size}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  )
}

export { Button, buttonVariants }
