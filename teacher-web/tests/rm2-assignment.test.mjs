import assert from "node:assert/strict"
import { registerHooks } from "node:module"
import { test } from "node:test"

// The Vite sources use extensionless local imports.
registerHooks({
  resolve(specifier, context, nextResolve) {
    return nextResolve(specifier === "./assignment" ? "./assignment.ts" : specifier, context)
  },
})

const { RM2_ROLE_FIELDS, rm2Issues, setRm2Field, toRm2Assignment, toRm2Form } =
  await import("../src/features/labs/modem-setup/rm2Assignment.ts")

const plan = {
  hub: {
    tx_khz: 6107458,
    rx_khz: 3786306,
    ip_address: "192.168.4.1",
    svlan: 4,
    pc_address: "192.168.4.3",
  },
  inroute: { rx_khz: 3784478, ip_address: "192.168.4.2" },
  station1: {
    tx_khz: 6113694,
    rx_khz: 3792542,
    ip_address: "192.168.6.1",
    svlan: 6,
    pc_address: "192.168.6.2",
  },
  station2: {
    tx_khz: 6115522,
    rx_khz: 3792542,
    ip_address: "192.168.5.1",
    svlan: 5,
    pc_address: "192.168.5.2",
  },
}

const issues = (form) => rm2Issues([{ group: 1, form }], 9900000)

test("RM2 plan round-trips the three PCs without adding a separate inroute PC", () => {
  assert.deepEqual(toRm2Assignment(toRm2Form(plan)), plan)
  assert.deepEqual(
    Object.keys(RM2_ROLE_FIELDS).filter((role) => RM2_ROLE_FIELDS[role].includes("pc_address")),
    ["hub", "station1", "station2"],
  )
})

test("editing the hub or station subnet moves its PC with it", () => {
  const form = setRm2Field(toRm2Form(plan), "hub", "ip_address", "192.168.40.1")
  assert.equal(form.hub.pc_address, "192.168.40.3")
  assert.equal(form.inroute.ip_address, "192.168.40.2")
  const station = setRm2Field(form, "station1", "ip_address", "192.168.41.1")
  assert.equal(station.station1.pc_address, "192.168.41.2")
  assert.deepEqual(issues(station), [])
})

test("RM2 form reports a PC in the wrong subnet or using a modem address", () => {
  const form = toRm2Form(plan)
  assert.match(
    issues(setRm2Field(form, "hub", "pc_address", "192.168.4.2"))[0]?.text ?? "",
    /занят модемом/,
  )
  assert.match(
    issues(setRm2Field(form, "station2", "pc_address", "192.168.7.2"))[0]?.text ?? "",
    /одной сети/,
  )
})
