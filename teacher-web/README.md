# Heimdall — кабинет преподавателя

React 19 + TypeScript + Vite, Tailwind CSS 4, компоненты в стиле shadcn/ui (Radix), TanStack Query, React Router. Авторы: Пиминов М.А. 333 гр, Паршиков Р.Е. 333 гр, Остриков В.А. 333 гр.

## Разработка

Сначала запустите сервер (см. `backend/README.md`), затем:

```bash
npm install
npm run dev
```

Кабинет: http://localhost:5173. Запросы `/api` Vite проксирует на http://localhost:8000; другой адрес можно задать через `HEIMDALL_API`.

## Команды

| Команда                              | Что делает                                                               |
| ------------------------------------ | ------------------------------------------------------------------------ |
| `npm run dev`                        | Dev-сервер с горячей перезагрузкой                                       |
| `npm run build`                      | Проверка типов и сборка в `dist/`. Сервер Heimdall сам раздаёт эту папку |
| `npm run gen:api`                    | Обновить типы API (`src/lib/api/schema.d.ts`) из схемы OpenAPI сервера   |
| `npm run lint` / `npm run typecheck` | ESLint / TypeScript                                                      |
| `npm run format`                     | Prettier (с сортировкой классов Tailwind)                                |

После изменения API на сервере выполните `npm run gen:api`: типы запросов и ответов обновятся, и TypeScript покажет, где код фронтенда нужно поправить.

## Структура

```
src/
├── components/       общие компоненты (layout, логотип, бейджи, диалоги)
│   └── ui/           базовые компоненты shadcn/ui
├── features/         разделы: about, admin, auth, dashboard, disciplines, groups, labs, materials,
│                     misc, modems, print, settings, students, tests
└── lib/              API-клиент, форматирование, авторы
```

Кабинет работает без интернета: шрифт Inter и иконки входят в сборку.
