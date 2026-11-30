// stores/machine.ts — 机器管理（M1–M9）的 pinia store（Task 12）。
import { defineStore } from 'pinia'

import {
  autoRegister,
  createMachine,
  deleteMachine,
  getWorkloads,
  listMachines,
  machineTest,
  putWorkloads,
  registerTest,
  updateMachine,
  type MachineDetail,
  type MachineTestResult,
  type RegisterTestResult
} from '@/api/machines'
import type { WorkloadRow } from '@/views/machines.viewmodel'

export const useMachineStore = defineStore('machine', {
  state: () => ({
    machines: [] as MachineDetail[],
    loading: false,
    error: '' as string,
    lastTest: null as RegisterTestResult | null,
    lastRegisterCode: '' as string,
    // Task 1: 分页元数据（后端 GET /machines page/page_size 扩展响应）。
    page: 1,
    pageSize: 0,  // 0 = 全量（兼容既有 fetch 不传分页）
    total: 0,
  }),
  getters: {
    byId: (state) => (id: string): MachineDetail | undefined =>
      state.machines.find((m) => m.machineId === id)
  },
  actions: {
    async fetch(arg?: string | { cluster?: string; page?: number; pageSize?: number }): Promise<void> {
      this.loading = true
      this.error = ''
      const params = typeof arg === 'string' ? { cluster: arg } : (arg ?? {})
      try {
        const payload = await listMachines(params)
        this.machines = payload.machines
        this.total = payload.total
        this.page = payload.page
        // 后端返回 snake_case page_size；同步给前端 pageSize。
        this.pageSize = payload.page_size
      } catch {
        this.error = 'machines.listFailed'
      } finally {
        this.loading = false
      }
    },
    async create(payload: {
      machineId: string
      addr?: string
      role?: string
      gpu?: string
      gpuTotalGb?: number | null
      platform?: string
      driver?: string
      clusterId?: string
      profile?: string | null
    }): Promise<string> {
      const created = await createMachine(payload)
      this.lastRegisterCode = created.registerCode
      await this.fetch()
      return created.registerCode
    },
    async update(id: string, payload: Partial<MachineDetail>): Promise<void> {
      await updateMachine(id, payload)
      await this.fetch()
    },
    async remove(id: string): Promise<void> {
      await deleteMachine(id)
      await this.fetch()
    },
    async saveWorkloads(id: string, workloads: WorkloadRow[]): Promise<void> {
      await putWorkloads(id, workloads)
      await this.fetch()
    },
    async loadWorkloads(id: string): Promise<WorkloadRow[]> {
      return (await getWorkloads(id)).workloads
    },
    async runRegisterTest(payload: {
      machineId: string
      addr?: string
      clusterId?: string
      simulate?: boolean
    }): Promise<RegisterTestResult> {
      this.lastTest = await registerTest(payload)
      await this.fetch()
      return this.lastTest
    },
    async runMachineTest(payload: {
      machineId: string
      simulate?: boolean
      timeoutMs?: number
    }): Promise<MachineTestResult> {
      const result = await machineTest(payload.machineId, {
        simulate: payload.simulate,
        timeoutMs: payload.timeoutMs
      })
      this.lastTest = result
      await this.fetch()
      return result
    },
    async acceptAutoRegister(payload: {
      clusterId?: string
      addr?: string
    }): Promise<{ machineId: string; registerCode: string }> {
      const accepted = await autoRegister(payload)
      await this.fetch()
      return accepted
    }
  }
})
