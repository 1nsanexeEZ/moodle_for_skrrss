/** Создатели платформы — выводятся на каждой странице кабинета. */
export const AUTHORS = [
  { name: "Пиминов М.А.", group: "333 гр", initials: "ПМ" },
  { name: "Паршиков Р.Е.", group: "333 гр", initials: "ПР" },
  { name: "Остриков В.А.", group: "333 гр", initials: "ОВ" },
] as const

export const AUTHORS_LINE = AUTHORS.map((a) => `${a.name} ${a.group}`).join(" & ")

export const APP_NAME = "Heimdall"
export const APP_VERSION = "1.0.10"
export const APP_RELEASE_DATE = "26.11.2026"
