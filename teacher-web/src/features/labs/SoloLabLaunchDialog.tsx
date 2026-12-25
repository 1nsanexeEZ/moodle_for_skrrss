import { Play, TriangleAlert } from "lucide-react"
import { useState, type FormEvent } from "react"
import { useNavigate } from "react-router"
import { toast } from "sonner"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { useGroups } from "@/features/groups/api"
import { useModems } from "@/features/modems/api"
import { errorText } from "@/lib/api/client"

import { useLabBoard, useLabGroupStudents, useStartLab, type Lab } from "./api"
import { ROLE_TITLES } from "./modem-setup/wiring"
import {
  buildSoloLaunch,
  soloModemOptions,
  soloPlanNumbers,
  SOLO_TRAINING_LABEL,
  SOLO_TX_WARNING,
  supportsSoloTraining,
} from "./soloTraining"

export function SoloLabLaunchDialog({ lab, onClose }: { lab: Lab; onClose: () => void }) {
  if (!supportsSoloTraining(lab)) return null
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{SOLO_TRAINING_LABEL}</DialogTitle>
          <DialogDescription>
            {lab.title} · отдельный запуск вне практического занятия.
          </DialogDescription>
        </DialogHeader>
        <SoloLaunchForm lab={lab} onClose={onClose} />
      </DialogContent>
    </Dialog>
  )
}

const selectClass =
  "h-9 w-full rounded-lg border bg-background px-2 text-sm text-foreground focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"

function SoloLaunchForm({
  lab,
  onClose,
}: {
  lab: Parameters<typeof soloPlanNumbers>[0]
  onClose: () => void
}) {
  const navigate = useNavigate()
  const start = useStartLab()
  const groups = useGroups()
  const modems = useModems()
  const board = useLabBoard()
  const [groupId, setGroupId] = useState<number>()
  const [studentId, setStudentId] = useState<number>()
  const [modemId, setModemId] = useState<number>()
  const [roleValue, setRoleValue] = useState("")
  const [plan, setPlan] = useState<number>()
  const [confirmed, setConfirmed] = useState(false)
  const students = useLabGroupStudents(groupId, lab.key)
  const availableModems =
    board.data && modems.data ? soloModemOptions(lab.key, modems.data, board.data.launches) : []
  const eligibleStudents = students.data?.filter((student) => student.admitted !== false) ?? []
  const roles = lab.modem_roles
  const role = roles.find((item) => item === roleValue)
  const plans = soloPlanNumbers(lab)
  const selectedPlan = plan !== undefined && plans.includes(plan) ? plan : undefined
  const selectedStudent = eligibleStudents.find((item) => item.id === studentId)
  const selectedModem = availableModems.find((item) => item.id === modemId)
  const loadError =
    groups.isError || modems.isError || board.isError || (groupId !== undefined && students.isError)
  const ready =
    !loadError &&
    groups.data?.some(({ id }) => id === groupId) &&
    selectedStudent &&
    selectedModem &&
    role &&
    selectedPlan !== undefined &&
    confirmed

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!ready || start.isPending || groupId === undefined) return
    start.mutate(
      buildSoloLaunch({
        labKey: lab.key,
        groupId,
        studentId: selectedStudent.id,
        modemId: selectedModem.id,
        role,
        plan: selectedPlan,
      }),
      {
        onSuccess: (launch) => {
          toast.success("Индивидуальная тренировка запущена")
          onClose()
          navigate(`/labs/launches/${launch.id}`)
        },
        onError: (error) => {
          toast.error(errorText(error))
          void board.refetch()
        },
      },
    )
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <fieldset disabled={start.isPending} className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-sm font-medium">
          Учебная группа
          <select
            className={selectClass}
            value={groupId ?? ""}
            onChange={(event) => {
              setGroupId(Number(event.target.value) || undefined)
              setStudentId(undefined)
            }}
          >
            <option value="">{groups.isPending ? "Загружаем группы…" : "Выберите группу"}</option>
            {groups.data?.map((group) => (
              <option key={group.id} value={group.id}>
                {group.name}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm font-medium">
          Обучающийся
          <select
            className={selectClass}
            disabled={groupId === undefined || students.isPending}
            value={selectedStudent?.id ?? ""}
            onChange={(event) => setStudentId(Number(event.target.value) || undefined)}
          >
            <option value="">
              {groupId !== undefined && students.isPending
                ? "Загружаем список…"
                : "Выберите обучающегося"}
            </option>
            {students.data?.map((student) => (
              <option key={student.id} value={student.id} disabled={student.admitted === false}>
                {student.full_name}
                {student.admitted === false && " (нет допуска)"}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm font-medium sm:col-span-2">
          Свободный модем
          <select
            className={selectClass}
            disabled={!availableModems.length}
            value={selectedModem?.id ?? ""}
            onChange={(event) => {
              setModemId(Number(event.target.value) || undefined)
              setConfirmed(false)
            }}
          >
            <option value="">
              {modems.isPending || board.isPending
                ? "Проверяем доступность…"
                : availableModems.length
                  ? "Выберите модем"
                  : "Нет свободных совместимых модемов на связи"}
            </option>
            {availableModems.map((modem) => (
              <option key={modem.id} value={modem.id}>
                {modem.title} · {modem.address}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm font-medium">
          Роль в задании
          <select
            className={selectClass}
            value={roleValue}
            onChange={(event) => setRoleValue(event.target.value)}
          >
            <option value="">Выберите роль</option>
            {roles.map((item) => (
              <option key={item} value={item}>
                {ROLE_TITLES[item]}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm font-medium">
          Частотный план
          <select
            className={selectClass}
            value={selectedPlan ?? ""}
            onChange={(event) => setPlan(Number(event.target.value) || undefined)}
          >
            <option value="">Выберите план</option>
            {plans.map((number) => (
              <option key={number} value={number}>
                План № {number}
              </option>
            ))}
          </select>
        </label>
      </fieldset>
      {loadError && (
        <p role="alert" className="text-sm text-destructive">
          Не удалось загрузить данные для запуска. Попробуйте открыть форму снова.
        </p>
      )}
      <div className="space-y-2 rounded-lg bg-warning/10 p-3 text-sm">
        <p className="flex gap-2 font-semibold">
          <TriangleAlert className="size-4 shrink-0 text-warning" />
          {SOLO_TX_WARNING}
        </p>
        <p>Проверяются настройки одного модема, без проверки связи с другими станциями.</p>
        <label className="flex items-start gap-2">
          <input
            type="checkbox"
            className="mt-1"
            checked={confirmed}
            disabled={!selectedModem || start.isPending}
            onChange={(event) => setConfirmed(event.target.checked)}
          />
          Подтверждаю, что модем отключён от общей шины ПЧ и его TX выключен.
        </label>
      </div>
      <DialogFooter>
        <Button type="button" variant="outline" disabled={start.isPending} onClick={onClose}>
          Отмена
        </Button>
        <Button type="submit" disabled={!ready || start.isPending}>
          <Play />
          {start.isPending ? "Запускаем…" : "Запустить тренировку"}
        </Button>
      </DialogFooter>
    </form>
  )
}
