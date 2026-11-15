/**
 * CSS кабинета для старых браузеров.
 *
 * Tailwind 4 пишет стили под браузеры 2023 года: всё лежит в каскадных слоях `@layer`, цвета с
 * прозрачностью (`bg-primary/12`) — через `color-mix()` от CSS-переменной. Chromium старше 99
 * (старые Яндекс.Браузер, Opera, Edge) слои выбрасывает целиком — страница остаётся без стилей,
 * а Chromium старше 111 (Chrome 109 — последний на Windows 7) вместо полупрозрачного цвета рисует
 * сплошной: бейджи и подсветки заливаются цветом текста.
 *
 * Плагин правит готовый CSS после сборки:
 * - разворачивает `@layer`: у Tailwind слои идут один раз и по порядку (properties → theme → base →
 *   components → utilities), поэтому без них порядок правил и каскад те же;
 * - к каждой переменной темы с цветом `#rrggbb` добавляет `--имя-rgb: r g b`, а перед блоком
 *   `@supports (color: color-mix(…))` — правило с `rgb(var(--имя-rgb) / N%)`. Новые браузеры
 *   берут color-mix из `@supports` ниже, старые — этот запасной цвет.
 *
 * oklch-цвета в hex переводит сама сборка (build.cssTarget в vite.config.ts).
 */
import postcss, { type AtRule, type Declaration, type Root, type Rule } from "postcss"
import type { Plugin } from "vite"

// color-mix(in oklab, var(--primary) 12%, transparent)
const COLOR_MIX =
  /^color-mix\(\s*in\s+okl(?:ab|ch)\s*,\s*var\(\s*(--[\w-]+)\s*\)\s+([\d.]+)%\s*,\s*transparent\s*\)$/i
const HEX = /^#([\da-f]{3}|[\da-f]{6})$/i

function hexChannels(hex: string): string {
  let digits = hex.slice(1)
  if (digits.length === 3) digits = [...digits].map((digit) => digit + digit).join("")
  const channels = [0, 2, 4].map((start) => parseInt(digits.slice(start, start + 2), 16))
  return channels.join(" ")
}

function unwrapLayers(root: Root): void {
  root.walkAtRules("layer", (layer) => {
    if (layer.nodes) layer.replaceWith(layer.nodes)
    else layer.remove() // `@layer a, b;` — только объявление порядка
  })
}

/** `--primary: #00797a` → рядом `--primary-rgb: 0 121 122`; возвращает имена таких переменных. */
function addRgbChannels(root: Root): Set<string> {
  const names = new Set<string>()
  root.walkDecls(/^--/, (decl) => {
    // В блоках @supports — те же цвета в display-p3 и lab: каналы sRGB берём только из hex.
    if (!HEX.test(decl.value.trim())) return
    decl.cloneAfter({ prop: `${decl.prop}-rgb`, value: hexChannels(decl.value.trim()) })
    names.add(decl.prop)
  })
  return names
}

function isColorMixSupports(node: AtRule): boolean {
  return node.name === "supports" && /color-mix/i.test(node.params)
}

function addColorMixFallbacks(root: Root, channels: Set<string>): void {
  root.walkAtRules("supports", (supports) => {
    if (!isColorMixSupports(supports)) return
    const fallbacks: Rule[] = []
    supports.each((child) => {
      if (child.type !== "rule") return
      const decls: Declaration[] = []
      child.each((node) => {
        if (node.type !== "decl") return
        const match = COLOR_MIX.exec(node.value.trim())
        if (!match || !channels.has(match[1])) return
        decls.push(
          postcss.decl({
            prop: node.prop,
            value: `rgb(var(${match[1]}-rgb) / ${match[2]}%)`,
            important: node.important,
          }),
        )
      })
      if (decls.length) fallbacks.push(postcss.rule({ selector: child.selector, nodes: decls }))
    })
    if (fallbacks.length) supports.before(fallbacks)
  })
}

export function legacyCss(css: string): string {
  const root = postcss.parse(css)
  unwrapLayers(root)
  addColorMixFallbacks(root, addRgbChannels(root))
  return root.toString()
}

export function legacyCssPlugin(): Plugin {
  return {
    name: "heimdall-legacy-css",
    apply: "build",
    enforce: "post",
    generateBundle(_options, bundle) {
      for (const file of Object.values(bundle)) {
        if (file.type === "asset" && file.fileName.endsWith(".css")) {
          file.source = legacyCss(String(file.source))
        }
      }
    },
  }
}
