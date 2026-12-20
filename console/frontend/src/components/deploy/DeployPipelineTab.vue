<template>
  <div class="card">
    <h3>{{ t('deploy.tab.pipeline') }} <span class="hint">{{ t('deploy.machineLevel') }} · {{ machineId }}</span></h3>

    <p v-if="instances.length > 1" class="note warn">
      {{ t('deploy.multiInstanceHint', { n: instances.length }) }}
    </p>

    <div class="tscroll">
      <table class="tbl">
        <thead>
          <tr>
            <th>{{ t('deploy.field.instanceId') }}</th>
            <th>{{ t('deploy.field.state') }}</th>
            <th>{{ t('deploy.field.profile') }}</th>
            <th>{{ t('deploy.field.baseUrl') }}</th>
            <th>{{ t('deploy.field.engineVersion') }}</th>
            <th>{{ t('deploy.field.pipelineSummary') }}</th>
            <th>{{ t('deploy.field.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in instances"
            :key="row.instanceId"
            :class="{ sel: selectedId === row.instanceId }"
            @click="$emit('select', row.instanceId)"
          >
            <td class="mono">{{ row.instanceId }}</td>
            <td>
              <span class="tag" :class="stateClass(row.state || '')">{{ row.state || DASH }}</span>
            </td>
            <td class="mono">{{ profile }}</td>
            <td class="mono">{{ row.baseUrl || DASH }}</td>
            <td class="mono">{{ row.engineVersion || snapshot?.pipeline_version || DASH }}</td>
            <!-- 原来 Pipeline 文档 panel 里的字段，合并成一个"摘要"列：state 标签 + version + digest + generated_at -->
            <td class="pipeline-summary">
              <div class="pipeline-summary-line">
                <span
                  v-if="snapshot?.state"
                  class="tag small"
                  :class="snapshotStateClass(snapshot.state)"
                >{{ snapshot.state }}</span>
                <span v-else class="hint small">{{ DASH }}</span>
                <span class="pipeline-summary-sep">·</span>
                <span class="mono">{{ snapshot?.pipeline_version || DASH }}</span>
              </div>
              <div class="pipeline-summary-line hint small">
                <span class="mono">{{ snapshot?.digest ? short(snapshot.digest) : DASH }}</span>
                <span class="pipeline-summary-sep">·</span>
                <span>{{ snapshot?.generated_at || snapshot?.reported_at || DASH }}</span>
              </div>
            </td>
            <td>
              <button class="btn sm" @click="$emit('gotoParams', row.instanceId, profile)">{{ t('deploy.modal.title') }}</button>
            </td>
          </tr>
          <tr v-if="!instances.length"><td colspan="7" class="hint">{{ DASH }}</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <!-- 引擎 Pipeline 阶段建议流程图 —— 三条独立箭头链 -->
  <div v-if="!allVisibleStages.length" class="card pipeline-flow-card">
    <h3>{{ t('deploy.pipelineFlow.title') }}</h3>
    <p class="hint">{{ t('deploy.pipelineFlow.noStages') }}</p>
  </div>
  <div v-else class="card pipeline-flow-card">
    <h3>
      {{ t('deploy.pipelineFlow.title') }}
      <span class="hint">{{ t('deploy.pipelineFlow.hint') }}</span>
    </h3>

    <div class="pipeline-flow">
      <!-- Row-A: 全局参数区（圆形节点，箭头串联 env → runtime → deploy） -->
      <div class="pipeline-flow-row pipeline-flow-row-global">
        <span class="pipeline-section-label global">
          {{ t('deploy.pipelineFlow.globalSection') }}
        </span>
        <template v-for="(stage, idx) in GLOBAL_STAGES" :key="`g-${stage}`">
          <div class="pipeline-node-wrapper">
            <a-tooltip placement="top" :mouse-enter-delay="150">
              <template #title>
                <div class="node-tooltip">
                  <div class="node-tooltip-title">
                    <span class="node-tooltip-code">{{ stage.toUpperCase() }}</span>
                    <span>{{ shortMeaning(stage) }}</span>
                  </div>
                  <div class="node-tooltip-desc">{{ STAGE_MEANINGS[stage] }}</div>
                </div>
              </template>
              <button
                type="button"
                class="pipeline-node pipeline-node-global"
                :class="[`pipeline-node-global-${stage}`, { active: selectedStage === stage }]"
                :aria-pressed="selectedStage === stage"
                @click="selectedStage = stage"
              >
                <span class="pipeline-node-label">
                  {{ stage.toUpperCase() }}
                  <span class="pipeline-node-count">{{ stageParamCount(stage) }}</span>
                </span>
                <span class="pipeline-node-desc global-node">{{ shortMeaning(stage) }}</span>
              </button>
            </a-tooltip>
            <a-button
              type="link"
              size="small"
              class="pipeline-node-action"
              @click.stop="emit('openParams', stage)"
            >
              ⚙ {{ t('deploy.modal.title') }}
            </a-button>
          </div>
          <span
            v-if="idx < GLOBAL_STAGES.length - 1"
            class="pipeline-arrow"
            aria-hidden="true"
          >→</span>
        </template>
      </div>

      <!-- Row-B: 引擎管线（矩形节点，箭头串联 VAD → STT → LLM → TTS，带模型下拉） -->
      <div class="pipeline-flow-row pipeline-flow-row-engine">
        <span class="pipeline-section-label engine">
          ENGINE
        </span>
        <template v-for="(stage, idx) in ENGINE_STAGES" :key="`e-${stage}`">
          <div class="pipeline-node-wrapper">
            <a-tooltip placement="top" :mouse-enter-delay="150">
              <template #title>
                <div class="node-tooltip">
                  <div class="node-tooltip-title">
                    <span class="node-tooltip-code">{{ stage.toUpperCase() }}</span>
                    <span>{{ shortMeaning(stage) }}</span>
                  </div>
                  <div class="node-tooltip-desc">{{ STAGE_MEANINGS[stage] }}</div>
                  <div v-if="stageBackends(stage).length" class="node-tooltip-backends">
                    <div class="node-tooltip-backends-title">{{ t('deploy.pipelineFlow.availableBackends') }}</div>
                    <ul class="node-tooltip-backends-list">
                      <li v-for="b in stageBackends(stage)" :key="b.backend">
                        <span class="mono">{{ b.backend }}</span>
                        <span class="hint">— {{ b.label }}</span>
                      </li>
                    </ul>
                  </div>
                </div>
              </template>
              <button
                type="button"
                class="pipeline-node"
                :class="{ active: selectedStage === stage }"
                :aria-pressed="selectedStage === stage"
                @click="selectedStage = stage"
              >
                <span class="pipeline-node-label">
                  {{ stage.toUpperCase() }}
                  <span class="pipeline-node-count">{{ stageParamCount(stage) }}</span>
                </span>
                <span class="pipeline-node-desc">{{ shortMeaning(stage) }}</span>
              </button>
            </a-tooltip>
            <div v-if="hasModelDropdown(stage)" class="pipeline-node-select" @click.stop>
              <a-select
                :value="currentModelOf(stage) ?? undefined"
                :options="optionsOf(stage)"
                :placeholder="t('deploy.pipelineFlow.modelPlaceholder', { stage: stage.toUpperCase() })"
                :disabled="!optionsOf(stage).length && !currentModelOf(stage)"
                allow-clear
                show-search
                :filter-option="filterModelOption"
                @update:value="(v: string | undefined) => onModelChange(stage, v ?? '')"
              />
            </div>
            <a-button
              type="link"
              size="small"
              class="pipeline-node-action"
              @click.stop="emit('openParams', stage)"
            >
              ⚙ {{ t('deploy.modal.title') }}
            </a-button>
          </div>
          <span
            v-if="idx < ENGINE_STAGES.length - 1"
            class="pipeline-arrow"
            aria-hidden="true"
          >→</span>
        </template>
      </div>

      <!-- Row-C: 对外服务区（矩形节点，箭头串联 SERVER → CLIENT，独立配色，client 只读徽章） -->
      <div class="pipeline-flow-row pipeline-flow-row-peripheral">
        <span class="pipeline-section-label peripheral">
          {{ t('deploy.pipelineFlow.peripheralSection') }}
        </span>
        <template v-for="(stage, idx) in PERIPHERAL_STAGES" :key="`p-${stage}`">
          <div class="pipeline-node-wrapper">
            <a-tooltip placement="top" :mouse-enter-delay="150">
              <template #title>
                <div class="node-tooltip">
                  <div class="node-tooltip-title">
                    <span class="node-tooltip-code">{{ stage.toUpperCase() }}</span>
                    <span>{{ shortMeaning(stage) }}</span>
                  </div>
                  <div class="node-tooltip-desc">{{ STAGE_MEANINGS[stage] }}</div>
                </div>
              </template>
              <button
                type="button"
                class="pipeline-node pipeline-node-peripheral"
                :class="[`pipeline-node-peripheral-${stage}`, { active: selectedStage === stage }]"
                :aria-pressed="selectedStage === stage"
                @click="selectedStage = stage"
              >
                <span class="pipeline-node-label">
                  {{ stage.toUpperCase() }}
                  <span class="pipeline-node-count">{{ stageParamCount(stage) }}</span>
                </span>
                <span class="pipeline-node-desc">
                  {{ shortMeaning(stage) }}
                  <span v-if="stage === 'client'" class="pipeline-node-badge readonly">{{ t('deploy.pipelineFlow.readonly') }}</span>
                </span>
              </button>
            </a-tooltip>
            <a-button
              type="link"
              size="small"
              class="pipeline-node-action"
              @click.stop="emit('openParams', stage)"
            >
              ⚙ {{ t('deploy.modal.title') }}
            </a-button>
          </div>
          <span
            v-if="idx < PERIPHERAL_STAGES.length - 1"
            class="pipeline-arrow"
            aria-hidden="true"
          >→</span>
        </template>
      </div>
    </div>

    <!-- 选中阶段的属性值面板（所有 9 类 stage 通用） -->
    <div v-if="selectedStage" class="pipeline-stage-detail">
      <div class="pipeline-stage-detail-header">
        <div>
          <strong>{{ selectedStage.toUpperCase() }}</strong>
          <span class="hint"> — {{ STAGE_MEANINGS[selectedStage] || '' }}</span>
          <span v-if="currentModelOf(selectedStage)" class="pipeline-node-badge readonly inline current-model-badge">
            {{ t('deploy.pipelineFlow.currentModel') }}: {{ currentModelOf(selectedStage) }}
          </span>
          <span v-if="selectedStage === 'client'" class="pipeline-node-badge readonly inline">{{ t('deploy.pipelineFlow.readonly') }}</span>
        </div>
        <span class="hint">{{ t('deploy.pipelineFlow.paramCount', { n: stageParamCount(selectedStage) }) }}</span>
      </div>

      <dl v-if="stageRows(selectedStage).length" class="kv pipeline-stage-kv">
        <template v-for="row in stageRows(selectedStage)" :key="row.key">
          <dt>
            <span class="mono">{{ row.key }}</span>
            <span v-if="row.type" class="hint small">· {{ row.type }}</span>
            <span v-if="row.effect" class="hint small">· {{ effectLabel(row.effect) }}</span>
          </dt>
          <dd>
            <!-- 草稿 patch 优先 → 实际值 → 目录默认 -->
            <template v-if="resolveDraft(row.key) !== undefined && resolveDraft(row.key) !== null">
              <span class="val draft">{{ resolveDraft(row.key) }}</span>
              <span v-if="row.actual !== null && row.actual !== resolveDraft(row.key)" class="hint small">(was {{ row.actual }})</span>
            </template>
            <span v-else-if="row.actual !== null && row.actual !== undefined" class="val actual">{{ row.actual }}</span>
            <span v-else-if="row.expected !== null && row.expected !== undefined" class="val expected">{{ row.expected }}</span>
            <span v-else class="hint">{{ DASH }}</span>
            <span
              v-if="row.default !== null && row.default !== undefined
                && row.actual !== String(row.default)
                && resolveDraft(row.key) === undefined"
              class="hint small"
            >· {{ t('deploy.pipelineFlow.default', { d: row.default }) }}</span>
          </dd>
        </template>
      </dl>
      <p v-else class="hint">{{ t('deploy.pipelineFlow.emptyStage') }}</p>
    </div>
    <p v-else class="note">{{ t('deploy.pipelineFlow.clickHint') }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { DASH } from '@/utils/format'
import { useI18n } from 'vue-i18n'
import { ENGINE_STAGES, STAGE_MEANINGS, EFFECT_MEANINGS, BACKENDS_BY_STAGE, BACKEND_MEANINGS } from './catalogMeanings'
import { paramVisibleForModel } from '@/views/deploy.viewmodel'

interface PipelineParamRow {
  key: string
  stage?: string
  type?: string
  effect?: string
  actual?: string | null
  expected?: string | null
  default?: unknown
}

interface ModelOption {
  value: string
  label: string
}

const props = defineProps<{
  machineId: string
  profile: string
  instances: { instanceId: string; state: string; baseUrl?: string; engineVersion?: string }[]
  snapshot?: {
    pipeline_version?: string | null
    digest?: string | null
    generated_at?: string | null
    reported_at?: string | null
    state?: string | null
  } | null
  selectedId?: string
  /** 所有参数行（同 params tab 数据源），用于渲染阶段属性值列表 */
  rows?: PipelineParamRow[]
  /** 三个隔离 patch 字典 —— 用于解析草稿覆盖值 */
  hotPatch?: Record<string, string>
  modelPatch?: Record<string, string>
  opsPatch?: Record<string, string>
  /** 每个阶段当前使用的模型 ID（来自 agent 同步 / 机器负载） */
  stageModels?: Record<string, string | null | undefined>
  /** 每个阶段的可选模型列表（value = modelId, label = 显示名） */
  stageModelOptions?: Record<string, ModelOption[]>
  /** 每个引擎阶段当前模型的 backend 裸名；null/缺省 = 参数视图不过滤 */
  stageModelBackends?: Record<string, string | null>
}>()

const emit = defineEmits<{
  (e: 'gotoParams', instanceId: string, profile: string): void
  (e: 'select', instanceId: string): void
  (e: 'modelChange', stage: string, modelId: string): void
  (e: 'openParams', stage: string): void
}>()

const { t } = useI18n()
void props

/** 全局参数区阶段（上部箭头链：env → runtime → deploy）。 */
const GLOBAL_STAGES: ReadonlyArray<string> = ['env', 'runtime', 'deploy']

/** 对外服务区阶段（下部箭头链：server → client）。 */
const PERIPHERAL_STAGES: ReadonlyArray<string> = ['server', 'client']

/** 三条链的并集，用于空态判断。 */
const allVisibleStages = computed<string[]>(() => [
  ...GLOBAL_STAGES,
  ...ENGINE_STAGES,
  ...PERIPHERAL_STAGES,
])

/** 判断某节点是否需要渲染模型下拉（只有引擎 4 阶段有模型）。 */
function hasModelDropdown(stage: string): boolean {
  return ENGINE_STAGES.includes(stage)
}

/**
 * 节点上显示的短中文名：把 STAGE_MEANINGS 里括号中的细节去掉。
 *   '语音识别引擎（多实现并存：FireRed / OpenAI / NVIDIA）' → '语音识别引擎'
 */
function shortMeaning(stage: string): string {
  const full = STAGE_MEANINGS[stage] ?? ''
  const idx = full.indexOf('（')
  if (idx > 0) return full.slice(0, idx).trim()
  const idx2 = full.indexOf('(')
  if (idx2 > 0) return full.slice(0, idx2).trim()
  return full
}

/**
 * 某引擎阶段的可用 backend 列表（用于 tooltip 内的实现清单）。
 * 非引擎阶段返回空数组。
 */
function stageBackends(stage: string): Array<{ backend: string; label: string }> {
  const backends = (BACKENDS_BY_STAGE as Record<string, readonly string[]>)[stage] ?? []
  return backends.map((b) => ({
    backend: b,
    label: BACKEND_MEANINGS[b] ?? '',
  }))
}

/** 当前高亮的阶段节点；默认 null → 显示点击提示。 */
const selectedStage = ref<string | null>(null)

/** 返回某阶段拥有的参数行数（按当前所选模型的 backend 过滤口径）。 */
function stageParamCount(stage: string): number {
  return stageRows(stage).length
}

/** 某引擎阶段当前模型的 backend；null = 该阶段未选模型 / 模型不在注册表（不过滤）。 */
function backendOfStage(stage: string): string | null {
  return props.stageModelBackends?.[stage] ?? null
}

/** 返回某阶段的参数行列表：引擎阶段按当前模型 backend 过滤（共享参数恒显示）。 */
function stageRows(stage: string): PipelineParamRow[] {
  const backend = backendOfStage(stage)
  return (props.rows ?? []).filter(
    (r) => r.stage === stage && paramVisibleForModel(r as any, backend)
  )
}

/** 后端状态 → tag 颜色。 */
function stateClass(state: string): string {
  switch ((state || '').toLowerCase()) {
    case 'ok': case 'online': return 'ok'
    case 'warn': case 'stale': return 'warn'
    case 'err': case 'error': case 'offline': return 'err'
    default: return 'hint'
  }
}
function snapshotStateClass(state: string): string { return stateClass(state) }

/** digest 截短展示。 */
function short(s: string): string { return s && s.length > 12 ? s.slice(0, 12) + '…' : s }

/** effect 字段 → 含义短语。 */
function effectLabel(effect: string | undefined): string {
  if (!effect) return ''
  return EFFECT_MEANINGS[effect] ?? effect
}

/** 从三个 patch 字典里解析某个 key 的草稿值（命中第一个非空就返回）。 */
function resolveDraft(key: string): string | undefined {
  const h = props.hotPatch?.[key]
  if (h !== undefined && h !== '') return h
  const m = props.modelPatch?.[key]
  if (m !== undefined && m !== '') return m
  const o = props.opsPatch?.[key]
  if (o !== undefined && o !== '') return o
  return undefined
}

// —— 模型下拉辅助 ——

/** 某阶段当前正在使用的模型 ID（stageModels 由父组件计算，已含用户选择态优先）。 */
function currentModelOf(stage: string): string | null {
  const m = props.stageModels?.[stage]
  if (m !== undefined && m !== null && m !== '') return m
  return null
}

/** 某阶段的可选模型列表；若当前模型不在可选集中，会补一个 orphan 项避免下拉空选。 */
function optionsOf(stage: string): ModelOption[] {
  const base = props.stageModelOptions?.[stage] ?? []
  const current = currentModelOf(stage)
  if (current && !base.some((o) => o.value === current)) {
    // 当前模型不在可选列表里 → 追加 orphan 项，保留用户能看到当前值
    return [{ value: current, label: `${current} (${t('deploy.pipelineFlow.notInRegistry')})` }, ...base]
  }
  return base
}

/** a-select 的 filter-option 回调：按 value / label 子串匹配，忽略大小写。 */
function filterModelOption(input: string, option: ModelOption | null): boolean {
  if (!option) return false
  const needle = input.toLowerCase()
  return option.value.toLowerCase().includes(needle) || option.label.toLowerCase().includes(needle)
}

/** 模型下拉变更回调：向父组件发出 modelChange 事件，由父组件写入 modelPatch。 */
function onModelChange(stage: string, modelId: string): void {
  emit('modelChange', stage, modelId)
}
</script>

<style scoped lang="less">
tr.sel td {
  background: color-mix(in srgb, var(--s2s-color-primary) 14%, transparent);
  cursor: pointer;
}
tbody tr {
  cursor: pointer;
}

/* —— Pipeline 摘要列 —— */
.pipeline-summary {
  font-size: 12px;
  line-height: 1.45;
}
.pipeline-summary-line {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.pipeline-summary-sep {
  color: rgba(148, 163, 184, 0.35);
}
.tag.small {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 3px;
}

/* —— 阶段流程图（三条独立箭头链）—— */
.pipeline-flow-card {
  padding: 14px;
}
.pipeline-flow {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin: 8px 0 14px;
  padding: 14px;
  border-radius: 8px;
  background: rgba(15, 23, 42, 0.55);
  border: 1px solid rgba(148, 163, 184, 0.15);
}

/* 每条箭头链 = 一个横向 flex row */
.pipeline-flow-row {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 16px;
  position: relative;
}

/* section 标签：左侧竖条 + 文字 */
.pipeline-section-label {
  position: absolute;
  left: 8px;
  top: 50%;
  transform: translateY(-50%) rotate(-90deg);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 1.2px;
  padding: 2px 8px;
  border-radius: 3px;
  white-space: nowrap;
  user-select: none;
}
.pipeline-section-label.global {
  color: #fbbf24;
  background: rgba(251, 191, 36, 0.12);
  border: 1px solid rgba(251, 191, 36, 0.3);
}
.pipeline-section-label.engine {
  color: #60a5fa;
  background: rgba(59, 130, 246, 0.12);
  border: 1px solid rgba(96, 165, 250, 0.3);
}
.pipeline-section-label.peripheral {
  color: #a78bfa;
  background: rgba(167, 139, 250, 0.12);
  border: 1px solid rgba(167, 139, 250, 0.3);
}

/* —— 全局参数节点（env / runtime / deploy）—— 统一圆角矩形 */
.pipeline-node-global {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  min-width: 130px;
  min-height: 64px;
  border-radius: 8px;
  border: 1px solid;
  cursor: pointer;
  transition: all 0.18s ease;
  font-family: inherit;
  padding: 8px 14px;
  text-align: center;
}
.pipeline-node-global .pipeline-node-label {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.5px;
}
.pipeline-node-global .pipeline-node-desc.global-node {
  font-size: 11px;
  max-width: 150px;
  line-height: 1.25;
  opacity: 0.9;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pipeline-node-global .pipeline-node-count {
  font-size: 10px;
  padding: 0 5px;
  border-radius: 6px;
  background: rgba(0, 0, 0, 0.3);
  flex-shrink: 0;
}

/* env — 橙色系 */
.pipeline-node-global-env {
  background: rgba(251, 146, 60, 0.12);
  border-color: rgba(251, 146, 60, 0.55);
  color: #fed7aa;
}
.pipeline-node-global-env:hover,
.pipeline-node-global-env.active {
  background: rgba(251, 146, 60, 0.25);
  border-color: rgba(251, 146, 60, 0.9);
  box-shadow: 0 0 0 3px rgba(251, 146, 60, 0.2);
  color: #ffedd5;
}

/* runtime — 青色系 */
.pipeline-node-global-runtime {
  background: rgba(34, 211, 238, 0.12);
  border-color: rgba(34, 211, 238, 0.55);
  color: #a5f3fc;
}
.pipeline-node-global-runtime:hover,
.pipeline-node-global-runtime.active {
  background: rgba(34, 211, 238, 0.25);
  border-color: rgba(34, 211, 238, 0.9);
  box-shadow: 0 0 0 3px rgba(34, 211, 238, 0.2);
  color: #cffafe;
}

/* deploy — 紫色系 */
.pipeline-node-global-deploy {
  background: rgba(167, 139, 250, 0.12);
  border-color: rgba(167, 139, 250, 0.55);
  color: #ddd6fe;
}
.pipeline-node-global-deploy:hover,
.pipeline-node-global-deploy.active {
  background: rgba(167, 139, 250, 0.25);
  border-color: rgba(167, 139, 250, 0.9);
  box-shadow: 0 0 0 3px rgba(167, 139, 250, 0.2);
  color: #ede9fe;
}

/* —— 服务端矩形节点（server / client）—— 统一圆角矩形 */
.pipeline-node-peripheral {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  padding: 8px 14px;
  min-width: 130px;
  max-width: 180px;
  min-height: 64px;
  border: 1px solid;
  border-radius: 8px;
  cursor: pointer;
  transition: all 0.15s ease;
  font-family: inherit;
  position: relative;
}
.pipeline-node-peripheral .pipeline-node-label {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.5px;
}
.pipeline-node-peripheral .pipeline-node-desc {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  text-align: center;
  line-height: 1.3;
  max-width: 160px;
  opacity: 0.9;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pipeline-node-peripheral .pipeline-node-count {
  font-size: 10px;
  color: #e2e8f0;
  background: rgba(0, 0, 0, 0.3);
  padding: 0 5px;
  border-radius: 6px;
  flex-shrink: 0;
}

/* server — 深蓝 */
.pipeline-node-peripheral-server {
  background: rgba(30, 64, 175, 0.2);
  border-color: rgba(59, 130, 246, 0.4);
  color: #bfdbfe;
}
.pipeline-node-peripheral-server:hover,
.pipeline-node-peripheral-server.active {
  background: rgba(30, 64, 175, 0.35);
  border-color: rgba(59, 130, 246, 0.9);
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.25);
  color: #dbeafe;
}

/* client — 灰 */
.pipeline-node-peripheral-client {
  background: rgba(71, 85, 105, 0.25);
  border-color: rgba(148, 163, 184, 0.4);
  color: #cbd5e1;
}
.pipeline-node-peripheral-client:hover,
.pipeline-node-peripheral-client.active {
  background: rgba(71, 85, 105, 0.4);
  border-color: rgba(148, 163, 184, 0.9);
  box-shadow: 0 0 0 2px rgba(148, 163, 184, 0.25);
  color: #e2e8f0;
}

/* —— 只读徽章 —— */
.pipeline-node-badge.readonly {
  display: inline-block;
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.8px;
  padding: 0 5px;
  border-radius: 3px;
  color: #fecaca;
  background: rgba(239, 68, 68, 0.18);
  border: 1px solid rgba(239, 68, 68, 0.35);
  flex-shrink: 0;
}
/* 当前模型徽章（阶段详情头部）：蓝色系，非只读语义 */
.pipeline-node-badge.readonly.inline.current-model-badge {
  color: #93c5fd;
  background: rgba(96, 165, 250, 0.15);
  border-color: rgba(96, 165, 250, 0.4);
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.pipeline-node-badge.readonly.inline {
  font-size: 10px;
  padding: 0 5px;
  margin-left: 6px;
  vertical-align: middle;
}
.pipeline-node-wrapper {
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: center;
  min-width: 130px;
}
.pipeline-node-action {
  padding: 0 4px !important;
  font-size: 10px !important;
  color: rgba(148, 163, 184, 0.7) !important;
  line-height: 1 !important;
  min-height: unset !important;
  height: 18px !important;
  margin-top: 2px;
}
.pipeline-node-action:hover {
  color: #60a5fa !important;
  background: rgba(59, 130, 246, 0.1) !important;
}
.pipeline-node-select {
  width: 100%;
  min-width: 130px;
  .ant-select {
    width: 100%;
    font-size: 12px;
  }
  .ant-select-selector {
    border-radius: 4px !important;
    background: rgba(15, 23, 42, 0.75) !important;
    border-color: rgba(148, 163, 184, 0.25) !important;
    min-height: 30px !important;
  }
  .ant-select-selector .ant-select-selection-item {
    color: #e2e8f0;
    font-size: 12px;
    padding-left: 8px;
  }
  .ant-select-selector .ant-select-selection-placeholder {
    color: #64748b !important;
    font-size: 12px;
    padding-left: 8px;
  }
  .ant-select:not(.ant-select-disabled) .ant-select-selector:hover {
    border-color: rgba(96, 165, 250, 0.55) !important;
  }
  .ant-select-focused .ant-select-selector {
    border-color: rgba(59, 130, 246, 0.9) !important;
    box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.25) !important;
  }
  .ant-select-disabled {
    opacity: 0.5;
  }
}
.pipeline-node {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  padding: 8px 14px;
  min-width: 130px;
  max-width: 180px;
  min-height: 64px;
  border: 1px solid rgba(96, 165, 250, 0.25);
  border-radius: 8px;
  background: rgba(59, 130, 246, 0.08);
  color: #cbd5e1;
  cursor: pointer;
  transition: all 0.15s ease;
  font-family: inherit;
}
.pipeline-node:hover {
  border-color: rgba(96, 165, 250, 0.55);
  background: rgba(59, 130, 246, 0.18);
}
.pipeline-node.active {
  border-color: rgba(59, 130, 246, 0.9);
  background: rgba(59, 130, 246, 0.3);
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.25);
  color: #ffffff;
}
.pipeline-node-label {
  display: inline-flex;
  align-items: baseline;
  gap: 5px;
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.5px;
  color: #e2e8f0;
}
.pipeline-node-desc {
  font-size: 11px;
  color: #94a3b8;
  text-align: center;
  line-height: 1.3;
  max-width: 160px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pipeline-node.active .pipeline-node-desc {
  color: #cbd5e1;
}
.pipeline-node-count {
  font-size: 10px;
  color: #64748b;
  background: rgba(0, 0, 0, 0.3);
  padding: 0 5px;
  border-radius: 6px;
  flex-shrink: 0;
}
.pipeline-arrow {
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  color: rgba(96, 165, 250, 0.55);
  align-self: center;
  font-weight: 700;
  padding: 0 2px;
}

/* —— 选中阶段的属性值面板 —— */
.pipeline-stage-detail {
  border-top: 1px solid rgba(148, 163, 184, 0.15);
  padding-top: 10px;
}
.pipeline-stage-detail-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 6px;
  font-size: 13px;
}
.pipeline-stage-kv {
  display: grid;
  grid-template-columns: 1fr 1.2fr;
  gap: 2px 12px;
  max-height: 420px;
  overflow-y: auto;
  padding: 6px 8px;
  border-radius: 4px;
  background: rgba(15, 23, 42, 0.4);
  border: 1px solid rgba(148, 163, 184, 0.1);
  font-size: 12px;
}
.pipeline-stage-kv dt {
  display: flex;
  align-items: baseline;
  gap: 6px;
  color: #94a3b8;
  padding: 4px 0;
  border-bottom: 1px dashed rgba(148, 163, 184, 0.12);
}
.pipeline-stage-kv dt .mono {
  color: #e2e8f0;
}
.pipeline-stage-kv dd {
  color: #cbd5e1;
  padding: 4px 0;
  border-bottom: 1px dashed rgba(148, 163, 184, 0.12);
  display: flex;
  align-items: baseline;
  gap: 6px;
  flex-wrap: wrap;
}
.pipeline-stage-kv dd .val {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  padding: 1px 6px;
  border-radius: 3px;
  font-size: 11.5px;
}
.pipeline-stage-kv dd .val.draft {
  background: rgba(251, 191, 36, 0.18);
  color: #fde68a;
}
.pipeline-stage-kv dd .val.actual {
  background: rgba(59, 130, 246, 0.18);
  color: #bfdbfe;
}
.pipeline-stage-kv dd .val.expected {
  background: rgba(148, 163, 184, 0.18);
  color: #cbd5e1;
}
</style>

<!-- a-tooltip slot 内容 teleport 到 body 下，需要非 scoped 样式 -->
<style lang="less">
.node-tooltip {
  min-width: 220px;
  max-width: 320px;
  line-height: 1.5;
}
.node-tooltip-title {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 13px;
  font-weight: 700;
  margin-bottom: 4px;
}
.node-tooltip-code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 11px;
  padding: 1px 5px;
  border-radius: 3px;
  background: rgba(59, 130, 246, 0.2);
  color: #93c5fd;
  letter-spacing: 0.5px;
}
.node-tooltip-desc {
  font-size: 12px;
  color: #cbd5e1;
  opacity: 0.9;
}
.node-tooltip-backends {
  margin-top: 8px;
  padding-top: 6px;
  border-top: 1px dashed rgba(148, 163, 184, 0.25);
}
.node-tooltip-backends-title {
  font-size: 11px;
  font-weight: 600;
  color: #94a3b8;
  margin-bottom: 4px;
  letter-spacing: 0.3px;
}
.node-tooltip-backends-list {
  margin: 0;
  padding: 0;
  list-style: none;
  font-size: 11.5px;
}
.node-tooltip-backends-list li {
  padding: 2px 0;
  display: flex;
  align-items: baseline;
  gap: 6px;
}
</style>
