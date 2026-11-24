import { BookText, Download, LoaderCircle, Plus, Trash2 } from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import { ConfirmDialog } from "@/components/ConfirmDialog"
import { EmptyState } from "@/components/EmptyState"
import { PageHeader } from "@/components/PageHeader"
import { InlineLoader } from "@/components/StatusScreens"
import { Button } from "@/components/ui/button"
import { useDiscipline } from "@/features/disciplines/DisciplineProvider"
import { DisciplineTag } from "@/features/disciplines/DisciplineTag"
import { errorText } from "@/lib/api/client"
import { formatDate, pluralize } from "@/lib/format"

import {
  downloadMaterial,
  useDeleteMaterial,
  useMaterials,
  useSetMaterialLab,
  type Material,
} from "./api"
import { LabSelect } from "./LabSelect"
import { formatFileSize } from "./materialFiles"
import { MaterialUploadDialog } from "./MaterialUploadDialog"

export function MaterialsPage() {
  const { discipline } = useDiscipline()
  const { data: materials, isPending, isError, error } = useMaterials(discipline)
  const [uploading, setUploading] = useState(false)
  const [deleting, setDeleting] = useState<Material>()
  const remove = useDeleteMaterial()

  const addButton = (
    <Button onClick={() => setUploading(true)}>
      <Plus />
      Загрузить методичку
    </Button>
  )

  return (
    <>
      <PageHeader
        title="Методички"
        tag={<DisciplineTag discipline={discipline} />}
        description={
          materials?.length
            ? pluralize(materials.length, ["методичка", "методички", "методичек"])
            : "Учебные файлы, которые обучающиеся открывают в приложении"
        }
        actions={materials?.length ? addButton : undefined}
      />

      {isPending ? (
        <InlineLoader />
      ) : isError ? (
        <p className="text-destructive">{errorText(error)}</p>
      ) : !materials.length ? (
        <EmptyState
          icon={BookText}
          title="Методичек пока нет"
          description="Загрузите PDF, Word, PowerPoint, Excel или текстовый файл — обучающиеся увидят его в приложении в этой дисциплине."
          actions={addButton}
        />
      ) : (
        <div className="space-y-3">
          {materials.map((material) => (
            <MaterialRow
              key={material.id}
              material={material}
              onDelete={() => setDeleting(material)}
            />
          ))}
        </div>
      )}

      <MaterialUploadDialog open={uploading} onOpenChange={setUploading} discipline={discipline} />
      <ConfirmDialog
        open={!!deleting}
        onOpenChange={(open) => !open && setDeleting(undefined)}
        title={`Удалить «${deleting?.title ?? ""}»?`}
        description="Файл исчезнет из кабинета и у обучающихся в приложении. Это действие нельзя отменить."
        confirmLabel="Удалить"
        destructive
        pending={remove.isPending}
        onConfirm={() =>
          deleting &&
          remove.mutate(deleting.id, {
            onSuccess: () => {
              toast.success("Методичка удалена")
              setDeleting(undefined)
            },
            onError: (mutationError) => toast.error(errorText(mutationError)),
          })
        }
      />
    </>
  )
}

function MaterialRow({ material, onDelete }: { material: Material; onDelete: () => void }) {
  const [downloading, setDownloading] = useState(false)
  const setLab = useSetMaterialLab()

  async function download() {
    setDownloading(true)
    try {
      await downloadMaterial(material)
    } catch (downloadError) {
      toast.error(errorText(downloadError))
    } finally {
      setDownloading(false)
    }
  }

  return (
    <div className="flex items-center gap-4 rounded-2xl bg-card p-4 shadow-card sm:p-5">
      <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-foreground">
        <BookText className="size-5" />
      </span>
      <div className="min-w-0 flex-1">
        <h3 className="truncate font-semibold">{material.title}</h3>
        {material.description && (
          <p className="mt-0.5 text-sm text-muted-foreground">{material.description}</p>
        )}
        <p className="mt-1 truncate text-xs text-muted-foreground">
          {material.filename} · {formatFileSize(material.size_bytes)} ·{" "}
          {formatDate(material.created_at)}
          {material.uploaded_by_name && ` · ${material.uploaded_by_name}`}
        </p>
      </div>
      <LabSelect
        size="sm"
        className="hidden w-52 sm:flex"
        value={material.lab_key}
        disabled={setLab.isPending}
        onChange={(labKey) =>
          setLab.mutate(
            { materialId: material.id, labKey },
            {
              onSuccess: () =>
                toast.success(
                  labKey
                    ? "Методичка привязана к рабочему месту"
                    : "Методичка — для всей дисциплины",
                ),
              onError: (mutationError) => toast.error(errorText(mutationError)),
            },
          )
        }
      />
      <Button variant="outline" size="sm" disabled={downloading} onClick={() => void download()}>
        {downloading ? <LoaderCircle className="animate-spin" /> : <Download />}
        Скачать
      </Button>
      <Button variant="ghost" size="icon-sm" aria-label="Удалить" onClick={onDelete}>
        <Trash2 />
      </Button>
    </div>
  )
}
