import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import * as api from '@/api/services'
import type { ServiceCheck, ServiceDeploymentRow, ServiceInput, ServiceRow } from '@/api/services'
import { issueMachineCommand, listMachineCommands } from '@/api/machines'
import type { MachineCommandView } from '@/views/machines.viewmodel'
import { checkKey, probeKeyFor, type ServiceFormState } from '@/views/services.viewmodel'

const POLL_INTERVAL_MS = 1000
const POLL_MAX = 15
const TERMINAL = new Set(['succeeded', 'failed', 'expired'])

export const useServicesStore = defineStore('services', () => {
  const rows = ref<ServiceRow[]>([])
  const deployments = ref<ServiceDeploymentRow[]>([])
  const checks = ref<Record<string, ServiceCheck>>({})
  const lastCollectAt = ref<string | null>(null)
  const selected = ref<string>('')
  const loading = ref(false)
  const error = ref('')

  const current = computed(() => rows.value.find((row) => row.serviceId === selected.value) ?? null)

  function messageOf(caught: unknown): string {
    return caught instanceof Error ? caught.message : String(caught)
  }

  async function load(): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      const [services, overview] = await Promise.all([api.listServices(), api.listServiceDeployments()])
      rows.value = services.items
      deployments.value = overview.items
      checks.value = overview.checks
      lastCollectAt.value = overview.lastCollectAt
      if (!rows.value.some((row) => row.serviceId === selected.value)) {
        selected.value = rows.value[0]?.serviceId ?? ''
      }
    } catch (caught) {
      error.value = messageOf(caught)
      rows.value = []
      deployments.value = []
      checks.value = {}
      lastCollectAt.value = null
    } finally {
      loading.value = false
    }
  }

  function sleep(ms: number): Promise<void> {
    return new Promise((resolve) => setTimeout(resolve, ms))
  }

  async function waitForCommand(
    machineId: string,
    commandId: string
  ): Promise<MachineCommandView | null> {
    for (let attempt = 0; attempt < POLL_MAX; attempt += 1) {
      const list = await listMachineCommands(machineId, 100)
      const found = list.find((row) => row.commandId === commandId)
      if (found && TERMINAL.has(found.status)) return found
      if (attempt < POLL_MAX - 1) await sleep(POLL_INTERVAL_MS)
    }
    return null
  }

  async function verifyOne(
    serviceId: string,
    machineId: string,
    kind: string,
    port: number | null
  ): Promise<boolean> {
    try {
      const issued = await issueMachineCommand(machineId, 'verify_service', '', {
        service_id: probeKeyFor(kind, port)
      })
      const finished = await waitForCommand(machineId, issued.commandId)
      const ok = finished?.status === 'succeeded'
      checks.value[checkKey(serviceId, machineId)] = {
        ok,
        at: finished?.finishedAt || finished?.createdAt || new Date().toISOString(),
        status: finished?.status || 'expired',
        error: finished?.error || (ok ? '' : 'verification timeout')
      }
      return ok
    } catch (caught) {
      checks.value[checkKey(serviceId, machineId)] = {
        ok: false, at: new Date().toISOString(), status: 'failed', error: messageOf(caught)
      }
      return false
    }
  }

  async function verifyAll(): Promise<{ ok: number; total: number }> {
    let ok = 0
    let total = 0
    try {
      for (const row of rows.value) {
        total += 1
        if (await verifyOne(row.serviceId, row.machineId, row.kind, row.port)) ok += 1
      }
    } finally {
      await load()
    }
    return { ok, total }
  }

  async function collect(): Promise<{ count: number; ok: number; total: number }> {
    const machineIds = [...new Set(deployments.value.map((row) => row.machineId))]
    let ok = 0
    try {
      for (const machineId of machineIds) {
        const issued = await issueMachineCommand(machineId, 'refresh_model_deployments')
        if (await waitForCommand(machineId, issued.commandId)) ok += 1
      }
    } finally {
      await load()
    }
    return { count: deployments.value.length, ok, total: machineIds.length }
  }

  async function save(
    form: ServiceFormState & { regInfo?: Record<string, unknown> },
    mode: 'create' | 'edit'
  ): Promise<boolean> {
    try {
      const probeKey = probeKeyFor(form.kind, Number(form.portText))
      const endpoint = form.machineId ? `http://${form.machineId}:${form.portText}` : ''
      const body: ServiceInput = {
        serviceId: form.serviceId, machineId: form.machineId, kind: form.kind,
        engine: form.engine, port: Number(form.portText), endpoint,
        state: form.enabled ? 'registered' : 'draining',
        regInfo: form.regInfo ?? { vramGb: form.vram, probeKey },
        modelCardId: form.model || null
      }
      if (mode === 'create') await api.createService(body)
      else await api.updateService(form.serviceId, body)
      await load()
      return true
    } catch (caught) {
      error.value = messageOf(caught)
      return false
    }
  }

  async function remove(serviceId: string): Promise<boolean> {
    try {
      await api.deleteService(serviceId)
      await load()
      return true
    } catch (caught) {
      error.value = messageOf(caught)
      return false
    }
  }

  return {
    rows, deployments, checks, lastCollectAt, selected, loading, error, current,
    load, verifyOne, verifyAll, collect, save, remove
  }
})
