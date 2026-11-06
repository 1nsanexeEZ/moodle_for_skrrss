import { LoaderCircle, Search } from "lucide-react"
import { useEffect, useId, useRef, useState } from "react"
import { useNavigate } from "react-router"

import { StudentAvatar } from "@/components/StudentAvatar"
import { Input } from "@/components/ui/input"
import { useStudentSearch } from "@/features/students/api"
import { cn } from "@/lib/utils"

function useDebounced<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return debounced
}

/** Быстрый поиск студента по ФИО из любой страницы кабинета. */
export function StudentSearch({ className }: { className?: string }) {
  const [query, setQuery] = useState("")
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const debounced = useDebounced(query, 200)
  const { data, isFetching } = useStudentSearch(debounced)
  const navigate = useNavigate()
  const listId = useId()
  const containerRef = useRef<HTMLDivElement>(null)

  const results = debounced.trim().length >= 2 ? (data ?? []) : []
  const showPanel = open && query.trim().length >= 2

  useEffect(() => {
    function onClick(event: MouseEvent) {
      if (!containerRef.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener("mousedown", onClick)
    return () => document.removeEventListener("mousedown", onClick)
  }, [])

  function go(studentId: number) {
    setOpen(false)
    setQuery("")
    navigate(`/students/${studentId}`)
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (!results.length) return
    if (event.key === "ArrowDown") {
      event.preventDefault()
      setActive((i) => (i + 1) % results.length)
    } else if (event.key === "ArrowUp") {
      event.preventDefault()
      setActive((i) => (i - 1 + results.length) % results.length)
    } else if (event.key === "Enter") {
      event.preventDefault()
      go(results[Math.min(active, results.length - 1)].id)
    } else if (event.key === "Escape") {
      setOpen(false)
    }
  }

  return (
    <div ref={containerRef} className={cn("relative w-full max-w-md", className)}>
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
      <Input
        value={query}
        onChange={(e) => {
          setQuery(e.target.value)
          setActive(0)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={onKeyDown}
        placeholder="Найти студента…"
        className="h-9.5 rounded-full border-input bg-muted/70 pl-9 shadow-none transition-[color,background-color,border-color,box-shadow] duration-150 focus-visible:bg-card"
        role="combobox"
        aria-expanded={showPanel}
        aria-controls={listId}
      />
      {isFetching && (
        <LoaderCircle className="absolute top-1/2 right-3 size-4 -translate-y-1/2 animate-spin text-muted-foreground" />
      )}
      {showPanel && (
        <div
          id={listId}
          role="listbox"
          className="absolute inset-x-0 top-12 z-50 animate-in overflow-hidden rounded-2xl bg-popover p-1 text-popover-foreground shadow-raised fade-in-0 slide-in-from-top-1 motion-reduce:animate-none"
        >
          {results.length === 0 ? (
            <div className="px-3 py-6 text-center text-sm text-muted-foreground">
              {isFetching || debounced !== query ? "Ищем…" : "Никого не нашли"}
            </div>
          ) : (
            results.map((student, index) => (
              <button
                key={student.id}
                type="button"
                role="option"
                aria-selected={index === active}
                onMouseEnter={() => setActive(index)}
                onClick={() => go(student.id)}
                className={cn(
                  "flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left text-sm transition-colors duration-150",
                  index === active && "bg-accent text-accent-foreground",
                )}
              >
                <StudentAvatar name={student.full_name} />
                <span className="min-w-0 flex-1 truncate font-medium">{student.full_name}</span>
                <span className="shrink-0 text-xs text-muted-foreground">
                  гр. {student.group.name}
                </span>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  )
}
