// @vitest-environment jsdom
// W7「KV 探测调试」页：统计卡 / 事件表（真实 W6 后端扁平契约 + payload 回退）/
// 筛选提交 / 配置抽屉保存与重启提示 / 引擎不可达兜底。挂载手法沿用
// HistoryView.spec.ts（真实 i18n + Antd 插件 + attachTo body，Drawer 走 portal）。
import { flushPromises, mount, DOMWrapper, type VueWrapper } from '@vue/test-utils'
import { createPinia } from 'pinia'
import Antd, { message } from 'ant-design-vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import i18n from '@/i18n'
import {
  getKvProbeConfig,
  getKvProbeState,
  getKvProbeStats,
  listKvProbeEvents,
  saveKvProbeConfig
} from '@/api/kvProbe'
import type {
  KvProbeConfig,
  KvProbeConfigResult,
  KvProbeEvent,
  KvProbeEventPage,
  KvProbeState,
  KvProbeStats
} from '@/api/kvProbe'
import KvProbeView from './KvProbeView.vue'

// 组件库（a-table / a-switch / a-drawer / a-tooltip）在 jsdom 下需要的布局桩。
class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}
globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver
window.matchMedia = ((query: string) => ({
  matches: false,
  media: query,
  onchange: null,
  addListener: () => {},
  removeListener: () => {},
  addEventListener: () => {},
  removeEventListener: () => {},
  dispatchEvent: () => false
})) as typeof window.matchMedia

vi.mock('@/api/kvProbe', () => ({
  listKvProbeEvents: vi.fn(),
  getKvProbeStats: vi.fn(),
  getKvProbeState: vi.fn(),
  getKvProbeConfig: vi.fn(),
  saveKvProbeConfig: vi.fn()
}))

/** 真实 W6 /events 行形状：扁平 lcp 列 + payload 内保留引擎原始 probabilities/lcp。 */
const eventRow: KvProbeEvent = {
  id: 101,
  ts: '2025-12-20T12:00:00Z',
  session_id: 'sess-abc-123456',
  turn_id: '9',
  event_type: 'decision',
  source: 'engine',
  version: 1,
  lcp_version: 3,
  lcp_kept: 128,
  lcp_tail: 32,
  n_reused: 128,
  n_decoded: 0,
  probe_ms: 12.345,
  decision: 'SPEAK',
  confidence: 0.91,
  payload: {
    engine: 'duplexkit',
    seq: 7,
    probabilities: { w: 0.02, b: 0.03, s: 0.91, i: 0.04 },
    lcp: { kept_tokens: 128, tail_tokens: 32, fully_hit: true }
  }
}

const pageMock: KvProbeEventPage = { items: [eventRow], total: 1, page: 1, page_size: 50 }

/** 真实 W6 /stats 聚合形状（无 lcp_hit_rate / last_decision 等富字段）。 */
const statsMock: KvProbeStats = {
  window_s: 3600,
  session_id: null,
  event_count: 42,
  by_type: { decision: 10, partial_probe: 30, error: 2 },
  probe_samples: 40,
  probe_avg_ms: 12.1,
  probe_p50_ms: 11.2,
  probe_p95_ms: 33.4,
  latest_event_ts: '2025-12-20T12:00:00Z'
}

const configMock: KvProbeConfig = {
  enable_streaming_kv_probe: false,
  kv_probe_bridge_url: 'ws://127.0.0.1:8765/kv-probe',
  kv_probe_bridge_timeout_ms: 800,
  kv_probe_throttle_ms: 200,
  kv_probe_min_interval_ms: 120,
  kv_probe_ring_size: 1000,
  kv_backchannel_threshold: 0.6,
  kv_probe_enable_audio: true,
  kv_probe_overlap_enabled: false,
  kv_probe_controls_turn: true,
  kv_probe_prefetch_hint: false,
  kv_lcp_enabled: true,
  kv_lcp_suffix_only: true,
  kv_lcp_allowed_hosts: '127.0.0.1,localhost'
}

/** /state 透传引擎 ring 富统计，补齐 DB 聚合缺失的命中率/最近决策/概率。 */
const stateMock: KvProbeState = {
  enabled: true,
  engine_reachable: true,
  config: configMock,
  stats: {
    lcp_hit_rate: 0.8,
    last_decision: 'SPEAK',
    last_probabilities: { w: 0.02, b: 0.03, s: 0.91, i: 0.04 }
  },
  events: [eventRow]
}

let wrapper: VueWrapper | null = null

function mountView(): VueWrapper {
  wrapper = mount(KvProbeView, {
    attachTo: document.body,
    global: { plugins: [createPinia(), i18n, Antd] }
  })
  return wrapper
}

async function settled(wait = 40): Promise<void> {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, wait))
  await flushPromises()
}

function noopMessage(): unknown {
  return undefined
}

beforeEach(() => {
  vi.mocked(listKvProbeEvents).mockResolvedValue(pageMock)
  vi.mocked(getKvProbeStats).mockResolvedValue(statsMock)
  vi.mocked(getKvProbeState).mockResolvedValue(stateMock)
  vi.mocked(getKvProbeConfig).mockResolvedValue(configMock)
  vi.mocked(saveKvProbeConfig).mockResolvedValue({ applied: [], failed: [] } as KvProbeConfigResult)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
  vi.restoreAllMocks()
})

describe('KvProbeView W7', () => {
  it('渲染标题、引擎可达标记与归一后的六张统计卡', async () => {
    const view = mountView()
    await settled()

    expect(view.text()).toContain('KV 探测调试')
    expect(view.find('[data-testid="engine-tag"]').text()).toContain('引擎可达')

    expect(view.find('[data-testid="stat-total"]').text()).toContain('42')
    // lcp_hit_rate 来自 /state 富统计（0.8 → 80.0%）。
    expect(view.find('[data-testid="stat-lcp"]').text()).toContain('80.0%')
    // probe_p50_ms / probe_p95_ms 是 W6 /stats 的真实键名。
    expect(view.find('[data-testid="stat-p50"]').text()).toContain('11.2 ms')
    expect(view.find('[data-testid="stat-p95"]').text()).toContain('33.4 ms')
    // 错误数从 by_type.error 回退得到。
    expect(view.find('[data-testid="stat-errors"]').text()).toContain('2')
    const decisionCard = view.find('[data-testid="stat-decision"]').text()
    expect(decisionCard).toContain('SPEAK')
    expect(decisionCard).toContain('91%')

    // 概率条使用 /state 的 last_probabilities。
    expect(view.find('[data-testid="prob-bars"]').text()).toContain('0.91')
  })

  it('事件表渲染真实后端行：ISO 时间、扁平 LCP、payload 概率摘要与置信度', async () => {
    const view = mountView()
    await settled()

    const rows = document.body.querySelectorAll('.ant-table-tbody tr.ant-table-row')
    expect(rows.length).toBeGreaterThan(0)

    const tableText = view.find('[data-testid="event-table"]').text()
    // 决策列渲染本地化标签「发言」（原始 SPEAK 展示在统计卡）。
    expect(tableText).toContain('发言')
    expect(tableText).toContain('sess-abc-123456')
    // ISO 2025-12-20T12:00:00Z 在 TZ=UTC 下格式化为 12:00:00.000。
    expect(tableText).toContain('12:00:00.000')
    // 扁平 lcp_kept/lcp_tail。
    expect(tableText).toContain('128/32')
    // probabilities 从 payload 原始 JSON 回退。
    expect(tableText).toContain('w 0.02')
    expect(tableText).toContain('s 0.91')
    // confidence 列保留一位百分比。
    expect(tableText).toContain('91.0%')
  })

  it('提交 session 与事件类型筛选时，查询参数进入 listKvProbeEvents', async () => {
    const view = mountView()
    await settled()

    const typeSelect = view.find('select[data-testid="event-type-select"]')
    // meaningFirst：中文（英文原值）。
    expect(typeSelect.find('option[value="decision"]').text()).toContain('决策（decision）')

    await view.find('input[data-testid="session-input"]').setValue('sess-x')
    await typeSelect.setValue('decision')
    await view.find('[data-testid="filter-query"]').trigger('click')
    await settled()

    const lastQuery = vi.mocked(listKvProbeEvents).mock.calls.at(-1)?.[0]
    expect(lastQuery).toMatchObject({
      session_id: 'sess-x',
      event_type: 'decision',
      page: 1,
      page_size: 50
    })
  })

  it('配置抽屉：切换启用开关后保存，PUT patch 只含变更字段并提示成功', async () => {
    vi.mocked(saveKvProbeConfig).mockResolvedValueOnce({
      applied: ['enable_streaming_kv_probe'],
      failed: []
    } as KvProbeConfigResult)
    const successSpy = vi
      .spyOn(message, 'success')
      .mockImplementation(noopMessage as typeof message.success)

    const view = mountView()
    await settled()

    await view.find('[data-testid="open-config"]').trigger('click')
    await settled(100)

    const body = new DOMWrapper(document.body)
    const enableSwitch = body.find('button[data-testid="cfg-enable"]')
    expect(enableSwitch.exists()).toBe(true)
    expect(enableSwitch.attributes('aria-checked')).toBe('false')

    await enableSwitch.trigger('click')
    await flushPromises()
    expect(body.find('button[data-testid="config-save"]').attributes('disabled')).toBeUndefined()

    await body.find('button[data-testid="config-save"]').trigger('click')
    await settled(100)

    expect(saveKvProbeConfig).toHaveBeenCalledWith(
      expect.objectContaining({ enable_streaming_kv_probe: true })
    )
    expect(successSpy).toHaveBeenCalled()
  })

  it('保存返回 enable 字段 restart_required 失败时，警告含字段名与重启提示', async () => {
    vi.mocked(saveKvProbeConfig).mockResolvedValueOnce({
      applied: [],
      failed: [{ field: 'enable_streaming_kv_probe', reason: 'restart_required' }]
    } as KvProbeConfigResult)
    const warningSpy = vi
      .spyOn(message, 'warning')
      .mockImplementation(noopMessage as typeof message.warning)

    const view = mountView()
    await settled()

    await view.find('[data-testid="open-config"]').trigger('click')
    await settled(100)
    const body = new DOMWrapper(document.body)
    await body.find('button[data-testid="cfg-enable"]').trigger('click')
    await flushPromises()
    await body.find('button[data-testid="config-save"]').trigger('click')
    await settled(100)

    expect(saveKvProbeConfig).toHaveBeenCalledWith(
      expect.objectContaining({ enable_streaming_kv_probe: true })
    )
    const warned = warningSpy.mock.calls.map((call) => String(call[0])).join('\n')
    expect(warned).toContain('enable_streaming_kv_probe')
    expect(warned).toContain('restart_required')
    expect(warned).toContain('重启引擎')
  })

  it('state 显式 engine_reachable=false 时显示不可达，但事件表仍渲染', async () => {
    vi.mocked(getKvProbeState).mockResolvedValue({
      enabled: false,
      engine_reachable: false,
      events: [],
      stats: null
    } as KvProbeState)

    const view = mountView()
    await settled()

    expect(view.find('[data-testid="engine-tag"]').text()).toContain('引擎不可达')
    expect(document.body.querySelectorAll('.ant-table-tbody tr.ant-table-row').length).toBeGreaterThan(0)
    expect(view.find('[data-testid="event-table"]').text()).toContain('发言')
  })

  it('state 请求 reject 时静默降级为不可达且不影响事件表', async () => {
    vi.mocked(getKvProbeState).mockRejectedValueOnce(new Error('network down'))

    const view = mountView()
    await expect(settled()).resolves.toBeUndefined()

    expect(view.find('[data-testid="engine-tag"]').text()).toContain('引擎不可达')
    expect(view.find('[data-testid="event-table"]').text()).toContain('发言')
  })
})
