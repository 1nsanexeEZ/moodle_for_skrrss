import { zodResolver } from "@hookform/resolvers/zod"
import { Eye, EyeOff, LoaderCircle, LogIn } from "lucide-react"
import { useState } from "react"
import { Controller, useForm } from "react-hook-form"
import { Link, Navigate, useLocation, useNavigate } from "react-router"
import { z } from "zod"

import { FormField } from "@/components/FormField"
import { FullscreenLoader } from "@/components/StatusScreens"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { errorText } from "@/lib/api/client"

import { useAuthStatus, useLogin, useMe } from "./api"
import { AuthLayout } from "./AuthLayout"

const schema = z.object({
  login: z.string().trim().min(1, "Введите логин"),
  password: z.string().min(1, "Введите пароль"),
  remember: z.boolean(),
})

type FormValues = z.infer<typeof schema>

export function LoginPage() {
  const status = useAuthStatus()
  const me = useMe()
  const login = useLogin()
  const navigate = useNavigate()
  const location = useLocation()
  const [showPassword, setShowPassword] = useState(false)

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { login: "", password: "", remember: true },
  })

  if (status.isPending || me.isPending) return <FullscreenLoader />
  if (status.data?.setup_required) return <Navigate to="/register" replace />
  if (me.data) return <Navigate to="/" replace />

  const from = (location.state as { from?: string } | null)?.from ?? "/"

  const onSubmit = form.handleSubmit((values) =>
    login.mutate(values, { onSuccess: () => navigate(from, { replace: true }) }),
  )

  return (
    <AuthLayout>
      <div className="mb-8 space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight">Вход в кабинет</h1>
        <p className="text-sm text-muted-foreground">
          Введите логин и пароль, которые вы задали при регистрации.
        </p>
      </div>

      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        <FormField label="Логин" htmlFor="login" error={form.formState.errors.login?.message}>
          <Input id="login" autoComplete="username" autoFocus {...form.register("login")} />
        </FormField>

        <FormField
          label="Пароль"
          htmlFor="password"
          error={form.formState.errors.password?.message}
        >
          <div className="relative">
            <Input
              id="password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              className="pr-10"
              {...form.register("password")}
            />
            <button
              type="button"
              onClick={() => setShowPassword((v) => !v)}
              className="absolute top-1/2 right-2.5 -translate-y-1/2 text-muted-foreground hover:text-foreground"
              aria-label={showPassword ? "Скрыть пароль" : "Показать пароль"}
            >
              {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
            </button>
          </div>
        </FormField>

        <div className="flex items-center gap-2">
          <Controller
            control={form.control}
            name="remember"
            render={({ field }) => (
              <Checkbox
                id="remember"
                checked={field.value}
                onCheckedChange={(checked) => field.onChange(checked === true)}
              />
            )}
          />
          <Label htmlFor="remember" className="font-normal">
            Запомнить меня на 30 дней
          </Label>
        </div>

        {login.isError && (
          <div className="rounded-lg bg-destructive/10 px-3 py-2.5 text-sm text-destructive">
            {errorText(login.error)}
          </div>
        )}

        <Button type="submit" className="h-10 w-full" disabled={login.isPending}>
          {login.isPending ? <LoaderCircle className="animate-spin" /> : <LogIn />}
          Войти
        </Button>
      </form>

      <p className="mt-8 text-sm text-muted-foreground">
        Нет аккаунта?{" "}
        <Link to="/register" className="font-medium text-primary hover:underline">
          Зарегистрироваться
        </Link>
      </p>
      <p className="mt-3 text-xs text-muted-foreground">
        Забыли пароль? Сбросьте его на компьютере с сервером командой{" "}
        <code className="rounded bg-muted px-1 py-0.5">
          heimdall-server reset-password --login &lt;логин&gt;
        </code>
        .
      </p>
    </AuthLayout>
  )
}
