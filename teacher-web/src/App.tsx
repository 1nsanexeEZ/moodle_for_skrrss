import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { BookOpen, CalendarRange } from "lucide-react"
import { createBrowserRouter, RouterProvider } from "react-router"

import { AppLayout } from "@/components/layout/AppLayout"
import { ThemeProvider } from "@/components/theme-provider"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { AboutPage } from "@/features/about/AboutPage"
import { AdminPage } from "@/features/admin/AdminPage"
import { authKeys } from "@/features/auth/api"
import { LoginPage } from "@/features/auth/LoginPage"
import { RequireAuth } from "@/features/auth/RequireAuth"
import { RegisterPage } from "@/features/auth/RegisterPage"
import { DashboardPage } from "@/features/dashboard/DashboardPage"
import { GroupPage } from "@/features/groups/GroupPage"
import { GroupsPage } from "@/features/groups/GroupsPage"
import { ComingSoonPage } from "@/features/misc/ComingSoonPage"
import { NotFoundPage } from "@/features/misc/NotFoundPage"
import { PrintCodesPage } from "@/features/print/PrintCodesPage"
import { SettingsPage } from "@/features/settings/SettingsPage"
import { StudentPage } from "@/features/students/StudentPage"
import { LabMonitorPage } from "@/features/labs/LabMonitorPage"
import { LabsPage } from "@/features/labs/LabsPage"
import { ModemLabSetupPage } from "@/features/labs/modem-setup/ModemLabSetupPage"
import { MaterialsPage } from "@/features/materials/MaterialsPage"
import { ModemsPage } from "@/features/modems/ModemsPage"
import { MonitorPage } from "@/features/tests/MonitorPage"
import { SessionsPage } from "@/features/tests/SessionsPage"
import { TestEditorPage } from "@/features/tests/TestEditorPage"
import { TestsPage } from "@/features/tests/TestsPage"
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
  { path: "/register", element: <RegisterPage /> },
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
          { path: "tests", element: <TestsPage /> },
          { path: "tests/new", element: <TestEditorPage /> },
          { path: "tests/sessions", element: <SessionsPage /> },
          { path: "tests/sessions/:sessionId", element: <MonitorPage /> },
          { path: "tests/:testId", element: <TestEditorPage /> },
          { path: "labs", element: <LabsPage /> },
          { path: "labs/launches/:launchId", element: <LabMonitorPage /> },
          { path: "labs/setup/:labKey", element: <ModemLabSetupPage /> },
          { path: "modems", element: <ModemsPage /> },
          { path: "materials", element: <MaterialsPage /> },
          {
            path: "plans",
            element: (
              <ComingSoonPage
                icon={CalendarRange}
                title="Планы пар"
                description="Пара как набор практических занятий"
                features={[
                  "Конструктор плана: практические занятия по порядку с длительностью",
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
                  "Оценки за тесты, практические занятия и выставленные вручную",
                  "Исправление оценки прямо в таблице",
                  "Выгрузка в Excel",
                ]}
              />
            ),
          },
          { path: "settings", element: <SettingsPage /> },
          { path: "admin", element: <AdminPage /> },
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
