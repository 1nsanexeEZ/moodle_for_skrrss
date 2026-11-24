import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { useLabCatalog } from "@/features/labs/api"

/** Значение «без рабочего места»: пустую строку Radix Select в значениях не принимает. */
export const NO_LAB = "none"

/** Рабочее место методички: обучающийся увидит файл в задании этого РМ. */
export function LabSelect({
  id,
  value,
  onChange,
  size,
  className,
  disabled,
}: {
  id?: string
  value: string | null | undefined
  onChange: (labKey: string | null) => void
  size?: "sm" | "default"
  className?: string
  disabled?: boolean
}) {
  const { data: catalog } = useLabCatalog()
  return (
    <Select
      value={value ?? NO_LAB}
      onValueChange={(next) => onChange(next === NO_LAB ? null : next)}
      disabled={disabled}
    >
      <SelectTrigger id={id} size={size} className={className}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectItem value={NO_LAB}>Для всей дисциплины</SelectItem>
        {catalog?.map((lab) => (
          <SelectItem key={lab.key} value={lab.key}>
            {lab.title}
          </SelectItem>
        ))}
        {/* Методичка привязана к занятию, которого уже нет в каталоге, — показываем как есть. */}
        {value && catalog && !catalog.some((lab) => lab.key === value) && (
          <SelectItem value={value}>{value}</SelectItem>
        )}
      </SelectContent>
    </Select>
  )
}
