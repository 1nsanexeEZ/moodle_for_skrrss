/**
 * Недостающее в старых браузерах аудитории (Chrome 88–109, давние Яндекс.Браузер и Opera).
 * Синтаксис понижает сборка (build.target), а функции, которых в браузере нет, — здесь.
 * Подключается первым в main.tsx.
 */

// Array.prototype.at — Chrome 92.
if (!Array.prototype.at) {
  Object.defineProperty(Array.prototype, "at", {
    configurable: true,
    writable: true,
    value: function at<T>(this: T[], index: number): T | undefined {
      const i = Math.trunc(index) || 0
      return this[i < 0 ? this.length + i : i]
    },
  })
}
if (!String.prototype.at) {
  Object.defineProperty(String.prototype, "at", {
    configurable: true,
    writable: true,
    value: function at(this: string, index: number): string | undefined {
      const i = Math.trunc(index) || 0
      return this[i < 0 ? this.length + i : i]
    },
  })
}

// Object.hasOwn — Chrome 93.
if (!Object.hasOwn) {
  Object.defineProperty(Object, "hasOwn", {
    configurable: true,
    writable: true,
    value: (object: object, key: PropertyKey) => Object.prototype.hasOwnProperty.call(object, key),
  })
}

// structuredClone — Chrome 98; нужен схеме соединений (@xyflow), клонирует простые объекты.
if (typeof globalThis.structuredClone !== "function") {
  globalThis.structuredClone = (<T>(value: T): T =>
    value === undefined ? value : JSON.parse(JSON.stringify(value))) as typeof structuredClone
}

export {}
