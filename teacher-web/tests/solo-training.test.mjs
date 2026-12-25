import assert from "node:assert/strict"
import { test } from "node:test"
import { fileURLToPath } from "node:url"
import { createElement } from "react"
import { renderToStaticMarkup } from "react-dom/server"
import { createServer } from "vite"

import * as solo from "../src/features/labs/soloTraining.ts"

const workstations = [
  { key: "r448tn-c-band", role: "station2", field: "frequency_plans" },
  { key: "rm2", role: "rm2_inroute", field: "rm2_plans" },
  { key: "rm3", role: "rm3_station3", field: "rm3_plans" },
]

test("each RM launches exactly one modem role with the selected plan, independently of lessons", () => {
  for (const { key, role, field } of workstations) {
    const lab = {
      key,
      setup: "modems",
      integration_status: "server_polling",
      [field]: [{ number: 9 }],
    }
    assert.equal(solo.supportsSoloTraining(lab), true)
    assert.deepEqual(solo.soloPlanNumbers(lab), [9])
    const launch = solo.buildSoloLaunch({
      labKey: key,
      groupId: 1,
      studentId: 2,
      modemId: 3,
      role,
      plan: 9,
    })
    assert.deepEqual(launch.modem_pairs, [
      { modems: [{ student_id: 2, modem_id: 3, role }], frequency_plan: 9 },
    ])
    assert.equal(launch.lab_key, key)
    assert.equal(launch.group_id, 1)
    assert.equal(launch.solo, true)
    assert.deepEqual(launch.pairs, [])
    assert.equal(launch.allow_without_admission, false)
    assert.equal(Object.hasOwn(launch, "lesson_id"), false)
  }
  assert.equal(solo.supportsSoloTraining({ key: "uhp-scpc-link", setup: "modems" }), false)
})

test("only online compatible modems not reserved by any active launch are offered", () => {
  const cel = { title: "Свободен", model: "CEL-20X", state: "online" }
  const busy = { title: "Занят", model: "CEL-20X", state: "online" }
  const offline = { ...cel, title: "Отключён", state: "offline" }
  const incompatible = { ...cel, title: "РМ № 1", model: "UHP ACM S2 SCPC/Hub SW3" }
  const board = [{ pairs: [{ modems: [{ title: busy.title }] }] }]
  assert.deepEqual(solo.soloModemOptions("rm3", [cel, busy, offline, incompatible], board), [cel])
  assert.deepEqual(solo.soloModemOptions("r448tn-c-band", [incompatible], []), [incompatible])
})

test("the live monitor renders an individual RM without requiring another role", async () => {
  const vite = await createServer({
    root: fileURLToPath(new URL("../", import.meta.url)),
    server: { middlewareMode: true, ws: false },
  })
  try {
    const { ModemLabBoard } = await vite.ssrLoadModule("/src/features/labs/ModemLabBoard.tsx")
    const launch = {
      solo: true,
      status: "active",
      started_at: "2026-12-25T09:00:00Z",
      pairs: [
        {
          id: 1,
          position: 1,
          frequency_plan: 3,
          progress_percent: 50,
          modems: [{ position: 1, title: "Тестовый модем", role: "rm3_station3", state: "online" }],
          members: [],
        },
      ],
    }
    const html = renderToStaticMarkup(createElement(ModemLabBoard, { launch }))
    assert.match(html, /Настройка одного модема/)
    assert.match(html, /Star Station № 3/)
    assert.match(html, /план № 3/)
    assert.match(html, /Передача \(TX\) должна оставаться выключенной/)
    assert.doesNotMatch(html, /Связь поднята/)
    const regular = renderToStaticMarkup(
      createElement(ModemLabBoard, { launch: { ...launch, solo: false } }),
    )
    assert.match(regular, /Связь поднята/)
    assert.doesNotMatch(regular, /Передача \(TX\) должна оставаться выключенной/)
  } finally {
    await vite.close()
  }
})
