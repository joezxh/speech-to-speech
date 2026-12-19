// @vitest-environment jsdom
// 挂载策略（2026-12-16 环境实测结论）：
// 1) 本环境 VTU 的 global.stubs 机制失效（模板字符串 stub 与 render 函数 stub 均渲染为空，
//    既有跟踪用例 CatalogEntryDrawer.spec 同样失败），故不用 stubs。
// 2) 不装 antd 插件时 a-modal 是未知元素、内容内联渲染（自定义类名齐全，可断言）；
//    装了真实 antd 则 Modal teleport 到 body，wrapper 查询不到。
// 3) 因此 a-input / a-select / a-input-number / a-button 以未知元素渲染，
//    通过 attributes 断言绑定值；事件 emit 类断言在无组件实例时无法模拟，不在此覆盖
//    （setValue 事件链路由 DeployView.onParamInput 承接，属视图层胶水）。
import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import DeployParamsModal from './DeployParamsModal.vue'
import zhCN from '@/i18n/locales/zh-CN/deploy'
import { categoryOf, type ParamRow } from '@/views/deploy.viewmodel'
import type { MachineParamRow } from '@/api/machineConfig'

type FullRow = ParamRow & Pick<MachineParamRow, 'type' | 'choices'>

const i18n = createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': { deploy: zhCN } } })

function mountModal(partial: {
  rows?: FullRow[]
  hotPatch?: Record<string, string>
  modelPatch?: Record<string, string>
  opsPatch?: Record<string, string>
  defaultStage?: string
  stageModels?: Record<string, string | null>
  stageModelBackends?: Record<string, string | null>
  stageModelOptions?: Record<string, Array<{ value: string; label: string }>>
  modelDefaults?: Record<string, string>
  modelNotice?: string
  modelError?: string
  applyHot?: () => Promise<void>
  applyModel?: () => Promise<void>
  applyOps?: () => Promise<void>
  saveDraft?: () => Promise<void>
  draftSaving?: boolean
  draftNotice?: string
  draftError?: string
  hotLoading?: boolean
  modelLoading?: boolean
  opsLoading?: boolean
} = {}) {
  const defaultRows = makeSampleRows()
  return mount(DeployParamsModal, {
    props: {
      open: true,
      machineId: 'test-machine-1',
      profile: 'default',
      rows: defaultRows,
      hotPatch: {},
      modelPatch: {},
      opsPatch: {},
      ...partial,
    },
    global: { plugins: [i18n] },
  })
}

function mkRow(partial: Partial<FullRow>): FullRow {
  return {
    key: '',
    stage: undefined,
    backend: null,
    expected: null,
    actual: null,
    drift: false,
    effect: 'hot',
    type: undefined,
    choices: undefined,
    default: undefined,
    what: undefined,
    scope: undefined,
    draft: null,
    source: '',
    exposure: '',
    risk: '',
    anchor: '',
    ...partial,
  }
}

function makeSampleRows(): FullRow[] {
  return [
    mkRow({ stage: 'env', key: 'env.db_url', effect: 'both', type: 'string', actual: 'postgres://localhost', expected: 'postgres://localhost', default: '' }),
    mkRow({ stage: 'runtime', key: 'runtime.log_level', effect: 'hot', type: 'string', actual: 'info', expected: 'info', default: 'info' }),
    mkRow({ stage: 'runtime', key: 'runtime.metrics.enabled', effect: 'hot', type: 'boolean', actual: 'true', expected: 'true', default: 'true' }),
    mkRow({ stage: 'runtime', key: 'runtime.event_loop.size', effect: 'hot', type: 'integer', actual: '4096', expected: '4096', default: '4096' }),
    mkRow({ stage: 'vad', key: 'vad.backend', effect: 'ops', type: 'string', choices: ['silero', 'webrtc'], actual: 'silero', expected: 'silero', default: 'silero' }),
    mkRow({ stage: 'stt', key: 'runtime.stt.model_name', effect: 'both', type: 'string', scope: 'model', actual: 'parakeet-tdt', expected: 'parakeet-tdt', default: 'parakeet-tdt' }),
    mkRow({ stage: 'stt', key: 'stt.sample_rate', effect: 'hot', type: 'integer', actual: '16000', expected: '16000', default: '16000' }),
    mkRow({ stage: 'llm', key: 'llm.temperature', effect: 'hot', type: 'float', actual: '0.7', expected: '0.7', default: '0.7' }),
    mkRow({ stage: 'tts', key: 'tts.backend', effect: 'ops', type: 'string', choices: ['edge-tts'], actual: 'edge-tts', expected: 'edge-tts', default: 'edge-tts' }),
    mkRow({ stage: 'server', key: 'server.ws_port', effect: 'both', type: 'integer', actual: '8765', expected: '8765', default: '8765' }),
  ]
}

function findStageItem(wrapper: ReturnType<typeof mountModal>, stageName: string) {
  return wrapper.findAll('.dpm-tree-item').find(
    (w) => w.find('.dpm-tree-label').text() === stageName.toUpperCase()
  )!
}

describe('DeployParamsModal', () => {
  describe('基础渲染', () => {
    it('渲染 全部入口 + 9 个 stage 节点', () => {
      const wrapper = mountModal()
      const treeLabels = wrapper.findAll('.dpm-tree-label').map((w) => w.text())
      expect(treeLabels).toEqual(['全部', 'ENV', 'RUNTIME', 'DEPLOY', 'VAD', 'STT', 'LLM', 'TTS', 'SERVER', 'CLIENT'])
    })

    it('默认选中「全部」stage', () => {
      const wrapper = mountModal()
      expect(wrapper.find('.dpm-tree-item.selected .dpm-tree-label').text()).toBe('全部')
    })

    it('defaultStage prop 能覆盖默认选中', () => {
      const wrapper = mountModal({ defaultStage: 'llm' })
      expect(wrapper.find('.dpm-tree-item.selected .dpm-tree-label').text()).toBe('LLM')
    })

    it('标题栏渲染机器 ID（a-modal title 属性）', () => {
      const wrapper = mountModal()
      expect(wrapper.find('a-modal').attributes('title')).toContain('test-machine-1')
    })
  })

  describe('stage 切换', () => {
    it('点击左侧 STT 节点后选中并显示 STT 参数', async () => {
      const wrapper = mountModal()
      const sttItem = findStageItem(wrapper, 'stt')
      await sttItem.trigger('click')
      expect(wrapper.find('.dpm-tree-item.selected .dpm-tree-label').text()).toBe('STT')
      const keys = wrapper.findAll('.dpm-row-key').map((n) => n.text())
      expect(keys).toContain('runtime.stt.model_name')
      expect(keys).toContain('stt.sample_rate')
    })
  })

  describe('控件绑定（未知元素属性断言）', () => {
    it('有 choices 的参数渲染 a-select', async () => {
      const wrapper = mountModal()
      await findStageItem(wrapper, 'vad').trigger('click')
      expect(wrapper.find('a-select').exists()).toBe(true)
    })

    it('integer 类型渲染 a-input-number', async () => {
      const wrapper = mountModal()
      await findStageItem(wrapper, 'stt').trigger('click')
      expect(wrapper.find('a-input-number').exists()).toBe(true)
    })

    it('string 默认类型渲染 a-input', async () => {
      const wrapper = mountModal()
      await findStageItem(wrapper, 'runtime').trigger('click')
      expect(wrapper.find('a-input').exists()).toBe(true)
    })

    it('patch 有值时优先显示 patch（a-input value 绑定）', async () => {
      const wrapper = mountModal({ hotPatch: { 'runtime.log_level': 'debug' } })
      await findStageItem(wrapper, 'runtime').trigger('click')
      const input = wrapper.find('a-input')
      expect(input.attributes('value')).toBe('debug')
    })

    it('patch 无值时显示 actual（a-select value 绑定）', async () => {
      const wrapper = mountModal()
      await findStageItem(wrapper, 'vad').trigger('click')
      // 页面上可能有多个 a-select（含模型切换下拉），取参数行内的最后一个
      const selects = wrapper.findAll('a-select')
      const rowSelect = selects[selects.length - 1]
      expect(rowSelect.attributes('value')).toBe('silero')
    })

    it('defaultLoadParams 兜底：目录无值时显示模型默认值', async () => {
      const wrapper = mountModal({
        rows: [mkRow({ stage: 'stt', key: 'stt.qwen3_asr_beam', type: 'integer', backend: 'qwen3-asr', actual: null, expected: null, default: null })],
        stageModels: { stt: 'qwen3-asr-1.7b-hf' },
        stageModelBackends: { stt: 'qwen3-asr' },
        modelDefaults: { 'stt.qwen3_asr_beam': '2' },
      })
      await findStageItem(wrapper, 'stt').trigger('click')
      expect(wrapper.find('a-input-number').attributes('value')).toBe('2')
    })
  })

  describe('按所选模型 backend 过滤参数视图', () => {
    function backendRows(): FullRow[] {
      return [
        mkRow({ stage: 'stt', key: 'runtime.stt.model_name', type: 'string', scope: 'model', backend: null, actual: 'qwen3-asr-1.7b-hf', expected: 'qwen3-asr-1.7b-hf' }),
        mkRow({ stage: 'stt', key: 'stt.qwen3_asr_beam', type: 'integer', backend: 'qwen3-asr', actual: '1', expected: '1' }),
        mkRow({ stage: 'stt', key: 'stt.sense_voice_language', type: 'string', backend: 'sense-voice', actual: 'auto', expected: 'auto' }),
        mkRow({ stage: 'stt', key: 'stt.sample_rate', type: 'integer', backend: null, actual: '16000', expected: '16000' }),
      ]
    }

    it('选中 backend=qwen3-asr 的模型时，只显示该后端参数 + 共享参数', async () => {
      const wrapper = mountModal({
        rows: backendRows(),
        stageModels: { stt: 'qwen3-asr-1.7b-hf' },
        stageModelBackends: { stt: 'qwen3-asr' },
      })
      await findStageItem(wrapper, 'stt').trigger('click')
      const keys = wrapper.findAll('.dpm-row-key').map((n) => n.text())
      expect(keys).toContain('stt.qwen3_asr_beam')
      expect(keys).toContain('stt.sample_rate')
      expect(keys).not.toContain('stt.sense_voice_language')
    })

    it('未选模型（stageModelBackends 缺省）时显示该 stage 全部参数', async () => {
      const wrapper = mountModal({ rows: backendRows() })
      await findStageItem(wrapper, 'stt').trigger('click')
      const keys = wrapper.findAll('.dpm-row-key').map((n) => n.text())
      expect(keys).toContain('stt.qwen3_asr_beam')
      expect(keys).toContain('stt.sense_voice_language')
    })

    it('stage 徽章计数按过滤后的行数统计（3 = 共享2 + qwen3-asr专属1）', async () => {
      const wrapper = mountModal({
        rows: backendRows(),
        stageModels: { stt: 'qwen3-asr-1.7b-hf' },
        stageModelBackends: { stt: 'qwen3-asr' },
      })
      expect(findStageItem(wrapper, 'stt').text()).toContain('/3')
    })

    it('选中模型时显示模型上下文行（过滤说明 + 模型下拉回显当前值）', async () => {
      const wrapper = mountModal({
        rows: backendRows(),
        stageModels: { stt: 'qwen3-asr-1.7b-hf' },
        stageModelBackends: { stt: 'qwen3-asr' },
        stageModelOptions: { stt: [{ value: 'qwen3-asr-1.7b-hf', label: 'qwen3-asr-1.7b-hf · Qwen3 ASR' }] },
      })
      await findStageItem(wrapper, 'stt').trigger('click')
      expect(wrapper.find('.dpm-model-line').exists()).toBe(true)
      // 模型切换下拉回显当前模型（未知元素 → value 属性断言）
      const selects = wrapper.findAll('a-select')
      expect(selects.length).toBeGreaterThanOrEqual(1)
      expect(selects[0].attributes('value')).toBe('qwen3-asr-1.7b-hf')
    })

    it('引擎 stage 未选模型时仍显示下拉（placeholder 引导选择）', async () => {
      const wrapper = mountModal({
        rows: backendRows(),
        stageModelOptions: { stt: [{ value: 'qwen3-asr-1.7b-hf', label: 'qwen3-asr-1.7b-hf' }] },
      })
      await findStageItem(wrapper, 'stt').trigger('click')
      const select = wrapper.find('a-select')
      expect(select.exists()).toBe(true)
      expect(select.attributes('placeholder')).toContain('STT')
    })

    it('模型重载成功/失败反馈渲染在 footer 上方', () => {
      const err = mountModal({ modelError: '模型重载失败：boom' })
      expect(err.find('.dpm-feedback.error').exists()).toBe(true)
      expect(err.find('.dpm-feedback.error').text()).toContain('boom')
      const ok = mountModal({ modelNotice: '模型重载成功（asr）' })
      expect(ok.find('.dpm-feedback.ok').exists()).toBe(true)
      expect(ok.find('.dpm-feedback.ok').text()).toContain('模型重载成功')
    })
  })

  describe('patch 分类', () => {
    it('vad.backend → ops', () => {
      const row = makeSampleRows().find((r) => r.key === 'vad.backend')!
      expect(categoryOf(row)).toBe('ops')
    })

    it('runtime.log_level → hot', () => {
      const row = makeSampleRows().find((r) => r.key === 'runtime.log_level')!
      expect(categoryOf(row)).toBe('hot')
    })
  })

  describe('apply 按钮状态（disabled 属性绑定）', () => {
    function applyButtons(wrapper: ReturnType<typeof mountModal>) {
      return wrapper.findAll('a-button').filter((b) => b.attributes('type') === 'primary')
    }

    it('hotPatch 空时 apply-hot 按钮 disabled', () => {
      const wrapper = mountModal()
      const [hotBtn] = applyButtons(wrapper)
      expect(hotBtn.attributes('disabled')).toBeDefined()
    })

    it('hotPatch 非空时 apply-hot 按钮 enabled（disabled=false）', () => {
      const wrapper = mountModal({ hotPatch: { 'runtime.log_level': 'debug' } })
      const [hotBtn] = applyButtons(wrapper)
      expect(hotBtn.attributes('disabled')).toBe('false')
    })

    it('loading 时按钮 disabled（Button loading 态）', () => {
      const wrapper = mountModal({
        hotPatch: { 'runtime.log_level': 'debug' },
        hotLoading: true,
      })
      const [hotBtn] = applyButtons(wrapper)
      expect(hotBtn.attributes('disabled')).toBeDefined()
    })

    it('modelPatch 有值时模型重载按钮 enabled 且显示数量', () => {
      const applyModel = vi.fn()
      const wrapper = mountModal({
        modelPatch: { 'runtime.stt.model_name': 'x' },
        applyModel,
      })
      const [, modelBtn] = applyButtons(wrapper)
      expect(modelBtn.attributes('disabled')).toBe('false')
      expect(modelBtn.text()).toContain('(1)')
    })
  })

  describe('保存草稿按钮', () => {
    function saveButton(wrapper: ReturnType<typeof mountModal>) {
      return wrapper.findAll('a-button').find((b) => b.text().includes('保存草稿'))!
    }

    it('点击保存草稿会调用父组件落库回调', async () => {
      const saveDraft = vi.fn(async () => {})
      const wrapper = mountModal({ saveDraft })
      const btn = saveButton(wrapper)
      expect(btn.exists()).toBe(true)
      await btn.trigger('click')
      expect(saveDraft).toHaveBeenCalledTimes(1)
    })

    it('保存中不重复提交（disabled + loading）', () => {
      const wrapper = mountModal({ draftSaving: true })
      const btn = saveButton(wrapper)
      expect(btn.attributes('disabled')).toBeDefined()
      expect(btn.attributes('loading')).toBe('true')
    })

    it('保存结果通过 aria-live 反馈区播报', () => {
      const ok = mountModal({ draftNotice: '变更已保存到数据库（草稿）' })
      expect(ok.find('.dpm-feedback.ok[role="status"]').text()).toContain('已保存')
      const failed = mountModal({ draftError: '草稿保存失败：conflict' })
      expect(failed.find('.dpm-feedback.error[role="alert"]').text()).toContain('conflict')
    })
  })
})
