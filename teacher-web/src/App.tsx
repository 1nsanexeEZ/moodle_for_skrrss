import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { BookOpen, CalendarRange, ClipboardList, FlaskConical } from "lucide-react"
import { createBrowserRouter, RouterProvider } from "react-router"

import { AppLayout } from "@/components/layout/AppLayout"
import { ThemeProvider } from "@/components/theme-provider"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { AboutPage } from "@/features/about/AboutPage"
import { authKeys } from "@/features/auth/api"
import { LoginPage } from "@/features/auth/LoginPage"
import { RequireAuth } from "@/features/auth/RequireAuth"
import { SetupPage } from "@/features/auth/SetupPage"
import { DashboardPage } from "@/features/dashboard/DashboardPage"
import { GroupPage } from "@/features/groups/GroupPage"
import { GroupsPage } from "@/features/groups/GroupsPage"
import { ComingSoonPage } from "@/features/misc/ComingSoonPage"
import { NotFoundPage } from "@/features/misc/NotFoundPage"
import { PrintCodesPage } from "@/features/print/PrintCodesPage"
import { SettingsPage } from "@/features/settings/SettingsPage"
import { StudentPage } from "@/features/students/StudentPage"
import { isApiError } from "@/lib/api/client"

/** Сессия истекла посреди работы — сбрасываем пользователя, RequireAuth отправит на вход. */
function handleUnauthorized(error: unknown, queryKey?: readonly unknown[]) {
  if (isApiError(error, 401) && queryKey?.[0] !== "auth") {
    queryClient.setQueryData(authKeys.me, null)
  }
}

const queryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: (error, query) => handleUnauthorized(error, query.queryKey),
  }),
  mutationCache: new MutationCache({ onError: (error) => handleUnauthorized(error, []) }),
  defaultOptions: {
    queries: {
      staleTime: 20_000,
      retry: (count, error) =>
        !(isApiError(error) && error.status > 0 && error.status < 500) && count < 2,
    },
  },
})

const router = createBrowserRouter([
  { path: "/setup", element: <SetupPage /> },
  { path: "/login", element: <LoginPage /> },
  {
    element: <RequireAuth />,
    children: [
      { path: "/print/groups/:groupId/codes", element: <PrintCodesPage /> },
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: "groups", element: <GroupsPage /> },
          { path: "groups/:groupId", element: <GroupPage /> },
          { path: "students/:studentId", element: <StudentPage /> },
          {
            path: "tests",
            element: (
              <ComingSoonPage
                icon={ClipboardList}
                title="Тесты"
                description="Конструктор тестов и запуск для группы"
                features={[
                  "Вопросы с одним или несколькими правильными ответами, текстом или числом",
                  "Картинки в заданиях: перетаскиванием или вставкой из буфера",
                  "Перемешивание вопросов и вариантов, выборка из банка",
                  "Оценка 2–5 по порогам, проверка только на сервере",
                ]}
              />
            ),
          },
          {
            path: "labs",
            element: (
              <ComingSoonPage
                icon={FlaskConical}
                title="Лабораторные"
                description="Лабораторные работы с автоматической проверкой"
                features={[
                  "Шаги лабораторной: студент вводит полученное значение — частоту, КСВ, затухание",
                  "Проверка чисел с допуском (абсолютным или в %) и текста",
                  "Например: «Измерьте резонансную частоту контура, МГц» — верно в пределах ±0,5 %",
                  "Результаты сразу видны в дашборде пары",
                ]}
              />
            ),
          },
          {
            path: "plans",
            element: (
              <ComingSoonPage
                icon={CalendarRange}
                title="Планы пар"
                description="Пара как набор лабораторных работ"
                features={[
                  "Конструктор плана: лабораторные по порядку с длительностью",
                  "Запуск пары для группы одной кнопкой",
                  "Живая матрица «студенты × проверки»",
                ]}
              />
            ),
          },
          {
            path: "gradebook",
            element: (
              <ComingSoonPage
                icon={BookOpen}
                title="Журнал"
                description="Все оценки группы в одной таблице"
                features={[
                  "Оценки за тесты, лабораторные и выставленные вручную",
                  "Исправление оценки прямо в таблице",
                  "Выгрузка в Excel",
                ]}
              />
            ),
          },
          { path: "settings", element: <SettingsPage /> },
          { path: "about", element: <AboutPage /> },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
  },
])

export function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <TooltipProvider delayDuration={300}>
          <RouterProvider router={router} />
          <Toaster position="bottom-right" />
        </TooltipProvider>
      </QueryClientProvider>
    </ThemeProvider>
  )
}
