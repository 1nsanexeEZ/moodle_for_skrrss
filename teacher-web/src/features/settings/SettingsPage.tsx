import { zodResolver } from "@hookform/resolvers/zod"
import { LoaderCircle } from "lucide-react"
import { useEffect } from "react"
import { useForm } from "react-hook-form"
import { toast } from "sonner"
import { z } from "zod"

import { FormField } from "@/components/FormField"
import { PageHeader } from "@/components/PageHeader"
import { THEME_OPTIONS } from "@/components/theme-options"
import { useTheme } from "@/components/theme-provider"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useChangePassword, useMe, useUpdateProfile } from "@/features/auth/api"
import { errorText } from "@/lib/api/client"
import { cn } from "@/lib/utils"

function SettingsCard({
  title,
  description,
  children,
}: {
  title: string
  description: string
  children: React.ReactNode
}) {
  return (
    <section className="grid gap-6 rounded-2xl border bg-card p-6 shadow-xs md:grid-cols-[240px_minmax(0,1fr)]">
      <div>
        <h2 className="font-semibold">{title}</h2>
        <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      </div>
      <div>{children}</div>
    </section>
  )
}

const profileSchema = z.object({
  full_name: z.string().trim().min(2, "Укажите ФИО").max(200),
  login: z
    .string()
    .trim()
    .min(3, "Не короче 3 символов")
    .max(50)
    .regex(/^[A-Za-z0-9_.-]+$/, "Только латинские буквы, цифры и . _ -"),
})

function ProfileForm() {
  const { data: me } = useMe()
  const update = useUpdateProfile()
  const form = useForm<z.infer<typeof profileSchema>>({ resolver: zodResolver(profileSchema) })

  useEffect(() => {
    if (me) form.reset({ full_name: me.full_name, login: me.login })
  }, [me, form])

  const onSubmit = form.handleSubmit((values) =>
    update.mutate(values, {
      onSuccess: () => toast.success("Профиль сохранён"),
      onError: (error) => toast.error(errorText(error)),
    }),
  )

  return (
    <form onSubmit={onSubmit} className="max-w-md space-y-4" noValidate>
      <FormField label="ФИО" htmlFor="full_name" error={form.formState.errors.full_name?.message}>
        <Input id="full_name" {...form.register("full_name")} />
      </FormField>
      <FormField label="Логин" htmlFor="login" error={form.formState.errors.login?.message}>
        <Input id="login" autoComplete="username" {...form.register("login")} />
      </FormField>
      <Button type="submit" disabled={update.isPending || !form.formState.isDirty}>
        {update.isPending && <LoaderCircle className="animate-spin" />}
        Сохранить
      </Button>
    </form>
  )
}

const passwordSchema = z
  .object({
    current_password: z.string().min(1, "Введите текущий пароль"),
    new_password: z.string().min(8, "Не короче 8 символов").max(128),
    confirm: z.string(),
  })
  .refine((v) => v.new_password === v.confirm, {
    path: ["confirm"],
    message: "Пароли не совпадают",
  })

function PasswordForm() {
  const change = useChangePassword()
  const form = useForm<z.infer<typeof passwordSchema>>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { current_password: "", new_password: "", confirm: "" },
  })
  const { errors } = form.formState

  const onSubmit = form.handleSubmit(({ confirm: _, ...body }) =>
    change.mutate(body, {
      onSuccess: () => {
        toast.success("Пароль изменён", {
          description: "Вход на других устройствах завершён.",
        })
        form.reset()
      },
      onError: (error) => toast.error(errorText(error)),
    }),
  )

  return (
    <form onSubmit={onSubmit} className="max-w-md space-y-4" noValidate>
      <FormField
        label="Текущий пароль"
        htmlFor="current_password"
        error={errors.current_password?.message}
      >
        <Input
          id="current_password"
          type="password"
          autoComplete="current-password"
          {...form.register("current_password")}
        />
      </FormField>
      <FormField label="Новый пароль" htmlFor="new_password" error={errors.new_password?.message}>
        <Input
          id="new_password"
          type="password"
          autoComplete="new-password"
          {...form.register("new_password")}
        />
      </FormField>
      <FormField label="Повторите новый пароль" htmlFor="confirm" error={errors.confirm?.message}>
        <Input
          id="confirm"
          type="password"
          autoComplete="new-password"
          {...form.register("confirm")}
        />
      </FormField>
      <Button type="submit" disabled={change.isPending}>
        {change.isPending && <LoaderCircle className="animate-spin" />}
        Сменить пароль
      </Button>
    </form>
  )
}

function ThemePicker() {
  const { theme, setTheme } = useTheme()
  return (
    <div className="grid max-w-md grid-cols-3 gap-3">
      {THEME_OPTIONS.map(({ value, label, icon: Icon }) => (
        <button
          key={value}
          type="button"
          onClick={() => setTheme(value)}
          className={cn(
            "flex flex-col items-center gap-2 rounded-xl border p-4 text-sm transition-all",
            theme === value
              ? "border-primary bg-accent text-accent-foreground ring-2 ring-primary/20"
              : "hover:bg-muted",
          )}
        >
          <Icon className="size-5" />
          {label}
        </button>
      ))}
    </div>
  )
}

export function SettingsPage() {
  return (
    <>
      <PageHeader title="Настройки" description="Профиль преподавателя, пароль и внешний вид" />
      <div className="space-y-6">
        <SettingsCard
          title="Профиль"
          description="Как вас видят в кабинете. Логин нужен для входа."
        >
          <ProfileForm />
        </SettingsCard>
        <SettingsCard
          title="Пароль"
          description="После смены пароля все остальные входы (другие браузеры и компьютеры) завершатся."
        >
          <PasswordForm />
        </SettingsCard>
        <SettingsCard title="Оформление" description="Тема сохраняется в этом браузере.">
          <ThemePicker />
        </SettingsCard>
      </div>
    </>
  )
}
