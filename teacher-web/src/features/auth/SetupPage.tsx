import { zodResolver } from "@hookform/resolvers/zod"
import { LoaderCircle, Sparkles } from "lucide-react"
import { useForm } from "react-hook-form"
import { Navigate, useNavigate } from "react-router"
import { z } from "zod"

import { FormField } from "@/components/FormField"
import { FullscreenLoader } from "@/components/StatusScreens"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { errorText } from "@/lib/api/client"

import { useAuthStatus, useSetup } from "./api"
import { AuthLayout } from "./AuthLayout"

const schema = z
  .object({
    full_name: z.string().trim().min(2, "Укажите ФИО").max(200, "Слишком длинно"),
    login: z
      .string()
      .trim()
      .min(3, "Не короче 3 символов")
      .max(50, "Не длиннее 50 символов")
      .regex(/^[A-Za-z0-9_.-]+$/, "Только латинские буквы, цифры и символы . _ -"),
    password: z.string().min(8, "Пароль — не короче 8 символов").max(128),
    confirm: z.string(),
  })
  .refine((v) => v.password === v.confirm, { path: ["confirm"], message: "Пароли не совпадают" })

type FormValues = z.infer<typeof schema>

export function SetupPage() {
  const status = useAuthStatus()
  const setup = useSetup()
  const navigate = useNavigate()
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { full_name: "", login: "", password: "", confirm: "" },
  })
  const { errors } = form.formState

  if (status.isPending) return <FullscreenLoader />
  if (status.data && !status.data.setup_required) return <Navigate to="/login" replace />

  const onSubmit = form.handleSubmit(({ confirm: _, ...body }) =>
    setup.mutate(body, { onSuccess: () => navigate("/", { replace: true }) }),
  )

  return (
    <AuthLayout>
      <div className="mb-8 space-y-2">
        <div className="inline-flex items-center gap-1.5 rounded-full bg-accent px-2.5 py-1 text-xs font-medium text-accent-foreground">
          <Sparkles className="size-3.5" />
          Первый запуск
        </div>
        <h1 className="text-2xl font-semibold tracking-tight">Создайте аккаунт преподавателя</h1>
        <p className="text-sm text-muted-foreground">
          Аккаунт в Heimdall один — он нужен, чтобы никто, кроме вас, не открыл кабинет.
        </p>
      </div>

      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <FormField label="ФИО" htmlFor="full_name" error={errors.full_name?.message}>
          <Input
            id="full_name"
            placeholder="Иванов Иван Иванович"
            autoFocus
            {...form.register("full_name")}
          />
        </FormField>
        <FormField
          label="Логин"
          htmlFor="login"
          error={errors.login?.message}
          hint="Латинскими буквами, например ivanov"
        >
          <Input id="login" autoComplete="username" {...form.register("login")} />
        </FormField>
        <FormField label="Пароль" htmlFor="password" error={errors.password?.message}>
          <Input
            id="password"
            type="password"
            autoComplete="new-password"
            {...form.register("password")}
          />
        </FormField>
        <FormField label="Повторите пароль" htmlFor="confirm" error={errors.confirm?.message}>
          <Input
            id="confirm"
            type="password"
            autoComplete="new-password"
            {...form.register("confirm")}
          />
        </FormField>

        {setup.isError && (
          <div className="rounded-lg bg-destructive/10 px-3 py-2.5 text-sm text-destructive">
            {errorText(setup.error)}
          </div>
        )}

        <Button type="submit" className="mt-2 h-10 w-full" disabled={setup.isPending}>
          {setup.isPending && <LoaderCircle className="animate-spin" />}
          Создать аккаунт и войти
        </Button>
      </form>
    </AuthLayout>
  )
}
