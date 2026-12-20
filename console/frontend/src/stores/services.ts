import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import * as api from '@/api/services'
import type { ServiceCheck, ServiceDeploymentRow, ServiceInput, ServiceRow } from '@/api/services'
import { issueMachineCommand, listMachineCommands } from '@/api/machines'
import type { MachineCommandView } from '@/views/machines.viewmodel'
import {
  checkKey,
  parsePortText,
  parseRegInfoText,
  probeKeyFor,
  sanitizeRegInfo,
  type ServiceFormState
} from '@/views/services.viewmodel'

const POLL_INTERVAL_MS = 1000
const POLL_MAX = 15
const TERMINAL = new Set(['succeeded', 'failed', 'expired'])

/** 健康检查目标：ServiceRow 或表单保存后构造的最小行均可。 */
export type ServiceVerifyTarget = Pick<
  ServiceRow,
  'serviceId' | 'machineId' | 'kind' | 'port'
> & { endpoint?: string }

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

  /**
   * 下发 health_check（旧 Agent 仍兼容 verify_service 回执/overview）。
   * payload 至少含 service_id=probeKeyFor(kind, port)；有 endpoint 时同时给 endpoint/url。
   * 成功条件：命令终态 succeeded 且 result.ok !== false。
   */
  async function verifyOne(target: ServiceVerifyTarget): Promise<boolean> {
    const { serviceId, machineId, kind, port, endpoint } = target
    const key = checkKey(serviceId, machineId)
    try {
      const payload: Record<string, unknown> = { service_id: probeKeyFor(kind, port) }
      const normalizedEndpoint = (endpoint ?? '').trim()
      if (normalizedEndpoint) {
        payload.endpoint = normalizedEndpoint
        payload.url = normalizedEndpoint
      }
      const issued = await issueMachineCommand(machineId, 'health_check', '', payload)
      const finished = await waitForCommand(machineId, issued.commandId)
      const resultOk = (finished?.result as { ok?: unknown } | null)?.ok
      const ok = finished?.status === 'succeeded' && resultOk !== false
      checks.value[key] = {
        ok,
        at: finished?.finishedAt || finished?.createdAt || new Date().toISOString(),
        status: finished?.status || 'expired',
        error: finished?.error || (ok ? '' : 'verification timeout'),
        commandKind: finished?.kind || 'health_check',
        commandId: finished?.commandId || issued.commandId
      }
      return ok
    } catch (caught) {
      checks.value[key] = {
        ok: false, at: new Date().toISOString(), status: 'failed', error: messageOf(caught),
        commandKind: 'health_check'
      }
      return false
    }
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

  async function verifyAll(): Promise<{ ok: number; total: number }> {
    let ok = 0
    let total = 0
    try {
      for (const row of rows.value) {
        total += 1
        if (await verifyOne(row)) ok += 1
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

  /**
   * 直接保存台账（与验证解耦）：
   * - endpoint 始终使用表单显式值，绝不用 http://machineId:port 拼接；
   * - 空端口提交 null（不做 Number('')=0）；
   * - regInfo 来自表单 JSON 文本解析，并剥离 probeKey/vramGb；
   * - modelCardId 原样提交（空串 → null），由后端映射到部署关联。
   */
  async function save(form: ServiceFormState, mode: 'create' | 'edit'): Promise<boolean> {
    try {
      const port = parsePortText(form.portText)
      if (port === undefined) {
        error.value = 'services.validation.badPort'
        return false
      }
      const regInfoParsed = parseRegInfoText(form.regInfoText)
      if (!regInfoParsed.ok) {
        error.value = regInfoParsed.error
        return false
      }
      const modelCardId = form.model.trim() ? form.model.trim() : null
      const body: ServiceInput = {
        serviceId: form.serviceId.trim(),
        machineId: form.machineId,
        kind: form.kind,
        engine: form.engine,
        port,
        endpoint: form.endpoint.trim(),
        state: form.enabled ? 'registered' : 'draining',
        regInfo: sanitizeRegInfo(regInfoParsed.value),
        modelCardId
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
      // 删除的是当前选中行时先清空，避免 current 指向已消失数据；load 会重算首选。
      if (selected.value === serviceId) selected.value = ''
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
