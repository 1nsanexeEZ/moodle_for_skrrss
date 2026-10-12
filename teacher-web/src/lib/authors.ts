/** Создатели платформы — выводятся на каждой странице кабинета. */
export const AUTHORS = [
  { name: "Piminov M.A.", group: "333gr", initials: "PM" },
  { name: "Parshikov R.E.", group: "333gr", initials: "PR" },
  { name: "Ostrkov V.A.", group: "333gr", initials: "OV" },
] as const

export const AUTHORS_LINE = AUTHORS.map((a) => `${a.name} ${a.group}`).join(" & ")

export const APP_NAME = "Heimdall"
export const APP_VERSION = "0.1.0"
