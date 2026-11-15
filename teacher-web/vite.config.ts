import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

import { legacyCssPlugin } from "./vite/legacyCss"

const API_TARGET = process.env.HEIMDALL_API ?? "http://localhost:8000"

// Кабинет открывают с компьютеров аудитории, где браузеры бывают старыми: Chrome 109 на Windows 7,
// давние Яндекс.Браузер, Opera и Edge. Сборка понижает под них синтаксис JS и CSS (oklch → hex),
// legacyCssPlugin — слои @layer и color-mix. Ниже Chromium 88 не опускаемся: нужен :is()/:where().
const BROWSERS = ["chrome88", "edge88", "firefox78", "safari14"]

export default defineConfig({
  plugins: [react(), tailwindcss(), legacyCssPlugin()],
  build: {
    target: BROWSERS,
    cssTarget: BROWSERS,
  },
  resolve: {
    alias: { "@": path.resolve(import.meta.dirname, "./src") },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    // changeOrigin: false — Host остаётся localhost:5173 и совпадает с Origin,
    // поэтому CSRF-проверка сервера пропускает запросы dev-сервера.
    proxy: {
      "/api": { target: API_TARGET, changeOrigin: false },
      "/ws": { target: API_TARGET, ws: true, changeOrigin: false },
    },
  },
})
