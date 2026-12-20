<script setup lang="ts">
/**
 * KV 探测参数配置抽屉（W7 / D7）。
 * - 打开时用 GET /config 的 snake_case 回显填充草稿；
 * - 保存只提交相对服务端配置发生变化的字段（部分更新）；
 * - applied/failed 提示由父视图统一用 message 呈现（含 restart_required 重启提示）。
 */
import { computed, reactive, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import type { KvProbeConfig } from '@/api/kvProbe'

interface ConfigDraft {
  enable_streaming_kv_probe: boolean
  kv_probe_bridge_url: string
  kv_probe_bridge_timeout_ms: number | null
  kv_probe_throttle_ms: number | null
  kv_probe_min_interval_ms: number | null
  kv_probe_ring_size: number | null
  kv_backchannel_threshold: number | null
  kv_probe_enable_audio: boolean
  kv_probe_overlap_enabled: boolean
  kv_probe_controls_turn: boolean
  kv_probe_prefetch_hint: boolean
  kv_lcp_enabled: boolean
  kv_lcp_suffix_only: boolean
  kv_lcp_allowed_hosts: string
}

type BooleanKey = {
  [K in keyof ConfigDraft]: ConfigDraft[K] extends boolean ? K : never
}[keyof ConfigDraft]

type NumberKey = {
  [K in keyof ConfigDraft]: ConfigDraft[K] extends number | null ? K : never
}[keyof ConfigDraft]

const props = defineProps<{
  open: boolean
  config: KvProbeConfig | null
  saving?: boolean
}>()

const emit = defineEmits<{
  (e: 'update:open', open: boolean): void
  (e: 'save', patch: Partial<KvProbeConfig>): void
}>()

const { t } = useI18n()

const BOOLEAN_FIELDS: Array<{ key: BooleanKey; labelKey: string }> = [
  { key: 'kv_probe_enable_audio', labelKey: 'kvprobe.drawer.f.audio' },
  { key: 'kv_probe_overlap_enabled', labelKey: 'kvprobe.drawer.f.overlap' },
  { key: 'kv_probe_controls_turn', labelKey: 'kvprobe.drawer.f.controls' },
  { key: 'kv_probe_prefetch_hint', labelKey: 'kvprobe.drawer.f.prefetch' },
  { key: 'kv_lcp_enabled', labelKey: 'kvprobe.drawer.f.lcp' },
  { key: 'kv_lcp_suffix_only', labelKey: 'kvprobe.drawer.f.suffixOnly' }
]

const NUMBER_FIELDS: Array<{
  key: NumberKey
  labelKey: string
  min?: number
  max?: number
  step?: number
}> = [
  { key: 'kv_probe_bridge_timeout_ms', labelKey: 'kvprobe.drawer.f.timeout', min: 0, step: 50 },
  { key: 'kv_probe_throttle_ms', labelKey: 'kvprobe.drawer.f.throttle', min: 0, step: 10 },
  { key: 'kv_probe_min_interval_ms', labelKey: 'kvprobe.drawer.f.minInterval', min: 0, step: 10 },
  { key: 'kv_probe_ring_size', labelKey: 'kvprobe.drawer.f.ringSize', min: 1, step: 8 },
  { key: 'kv_backchannel_threshold', labelKey: 'kvprobe.drawer.f.threshold', min: 0, max: 1, step: 0.01 }
]

function asBool(v: unknown): boolean {
  return v === true
}

function asText(v: unknown): string {
  return typeof v === 'string' ? v : ''
}

function asNum(v: unknown): number | null {
  if (typeof v === 'number' && Number.isFinite(v)) return v
  if (typeof v === 'string' && v.trim() !== '' && Number.isFinite(Number(v))) return Number(v)
  return null
}

function emptyDraft(): ConfigDraft {
  return {
    enable_streaming_kv_probe: false,
    kv_probe_bridge_url: '',
    kv_probe_bridge_timeout_ms: null,
    kv_probe_throttle_ms: null,
    kv_probe_min_interval_ms: null,
    kv_probe_ring_size: null,
    kv_backchannel_threshold: null,
    kv_probe_enable_audio: false,
    kv_probe_overlap_enabled: false,
    kv_probe_controls_turn: false,
    kv_probe_prefetch_hint: false,
    kv_lcp_enabled: false,
    kv_lcp_suffix_only: false,
    kv_lcp_allowed_hosts: ''
  }
}

function draftFromConfig(config: KvProbeConfig | null): ConfigDraft {
  const d = emptyDraft()
  if (!config) return d
  d.enable_streaming_kv_probe = asBool(config.enable_streaming_kv_probe)
  d.kv_probe_bridge_url = asText(config.kv_probe_bridge_url)
  d.kv_probe_bridge_timeout_ms = asNum(config.kv_probe_bridge_timeout_ms)
  d.kv_probe_throttle_ms = asNum(config.kv_probe_throttle_ms)
  d.kv_probe_min_interval_ms = asNum(config.kv_probe_min_interval_ms)
  d.kv_probe_ring_size = asNum(config.kv_probe_ring_size)
  d.kv_backchannel_threshold = asNum(config.kv_backchannel_threshold)
  d.kv_probe_enable_audio = asBool(config.kv_probe_enable_audio)
  d.kv_probe_overlap_enabled = asBool(config.kv_probe_overlap_enabled)
  d.kv_probe_controls_turn = asBool(config.kv_probe_controls_turn)
  d.kv_probe_prefetch_hint = asBool(config.kv_probe_prefetch_hint)
  d.kv_lcp_enabled = asBool(config.kv_lcp_enabled)
  d.kv_lcp_suffix_only = asBool(config.kv_lcp_suffix_only)
  d.kv_lcp_allowed_hosts = asText(config.kv_lcp_allowed_hosts)
  return d
}

const draft = reactive<ConfigDraft>(draftFromConfig(props.config))

// 仅在抽屉打开的瞬间用服务端配置重置草稿，避免保存失败刷新后冲掉用户修改。
watch(
  () => props.open,
  (open) => {
    if (open) Object.assign(draft, draftFromConfig(props.config))
  }
)

function setBool(key: BooleanKey, value: unknown): void {
  (draft as unknown as Record<string, unknown>)[key] = value === true
}

function setNum(key: NumberKey, value: unknown): void {
  (draft as unknown as Record<string, unknown>)[key] = asNum(value)
}

function setText(key: 'kv_probe_bridge_url' | 'kv_lcp_allowed_hosts', value: unknown): void {
  draft[key] = value === null || value === undefined ? '' : String(value)
}

/** a-drawer 的 update:open 回调参数显式标注，避免模板内联箭头参数隐式 any。 */
function onOpenUpdate(open: boolean): void {
  emit('update:open', open)
}

const patch = computed<Partial<KvProbeConfig>>(() => {
  const base = draftFromConfig(props.config)
  const out: Record<string, unknown> = {}
  ;(Object.keys(draft) as Array<keyof ConfigDraft>).forEach((key) => {
    if (draft[key] !== base[key]) out[key] = draft[key]
  })
  return out as Partial<KvProbeConfig>
})

const dirty = computed(() => Object.keys(patch.value).length > 0)

function close(): void {
  emit('update:open', false)
}

function submit(): void {
  emit('save', { ...patch.value })
}
</script>

<template>
  <a-drawer
    :open="open"
    :title="t('kvprobe.drawer.title')"
    placement="right"
    :width="520"
    :mask-closable="false"
    @update:open="onOpenUpdate"
  >
    <a-alert
      v-if="!config"
      type="info"
      show-icon
      class="kvp-drawer__alert"
      :message="t('kvprobe.drawer.emptyConfig')"
    />

    <a-form layout="vertical" class="kvp-form">
      <div class="kvp-form__section">
        <div class="kvp-switch-row kvp-switch-row--primary">
          <a-switch
            :checked="draft.enable_streaming_kv_probe"
            data-testid="cfg-enable"
            @update:checked="setBool('enable_streaming_kv_probe', $event)"
          />
          <div class="kvp-field-text">
            <span class="kvp-field-label">{{ t('kvprobe.drawer.f.enable') }}</span>
            <code class="kvp-field-name">enable_streaming_kv_probe</code>
          </div>
        </div>

        <a-form-item>
          <template #label>
            <span class="kvp-field-label">{{ t('kvprobe.drawer.f.bridgeUrl') }}</span>
            <code class="kvp-field-name">kv_probe_bridge_url</code>
          </template>
          <a-input
            :value="draft.kv_probe_bridge_url"
            placeholder="ws://127.0.0.1:8765/kv-probe"
            data-testid="cfg-bridge-url"
            @update:value="setText('kv_probe_bridge_url', $event)"
          />
        </a-form-item>

        <a-form-item v-for="field in NUMBER_FIELDS" :key="field.key">
          <template #label>
            <span class="kvp-field-label">{{ t(field.labelKey) }}</span>
            <code class="kvp-field-name">{{ field.key }}</code>
          </template>
          <a-input-number
            :value="draft[field.key]"
            :min="field.min"
            :max="field.max"
            :step="field.step"
            class="kvp-number"
            :data-testid="`cfg-${field.key}`"
            @update:value="setNum(field.key, $event)"
          />
        </a-form-item>
      </div>

      <div class="kvp-form__section">
        <div v-for="field in BOOLEAN_FIELDS" :key="field.key" class="kvp-switch-row">
          <a-switch
            :checked="draft[field.key]"
            :data-testid="`cfg-${field.key}`"
            @update:checked="setBool(field.key, $event)"
          />
          <div class="kvp-field-text">
            <span class="kvp-field-label">{{ t(field.labelKey) }}</span>
            <code class="kvp-field-name">{{ field.key }}</code>
          </div>
        </div>
      </div>

      <div class="kvp-form__section">
        <a-form-item>
          <template #label>
            <span class="kvp-field-label">{{ t('kvprobe.drawer.f.allowedHosts') }}</span>
            <code class="kvp-field-name">kv_lcp_allowed_hosts</code>
          </template>
          <a-textarea
            :value="draft.kv_lcp_allowed_hosts"
            :rows="2"
            placeholder="127.0.0.1,localhost"
            data-testid="cfg-allowed-hosts"
            @update:value="setText('kv_lcp_allowed_hosts', $event)"
          />
        </a-form-item>
      </div>
    </a-form>

    <template #footer>
      <div class="kvp-drawer-footer">
        <a-button @click="close">{{ t('kvprobe.drawer.close') }}</a-button>
        <a-button
          type="primary"
          :loading="saving"
          :disabled="!dirty"
          data-testid="config-save"
          @click="submit"
        >
          {{ saving ? t('kvprobe.drawer.saving') : t('kvprobe.drawer.save') }}
        </a-button>
      </div>
    </template>
  </a-drawer>
</template>

<style scoped>
.kvp-drawer__alert {
  margin-bottom: 14px;
}

.kvp-form__section {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-bottom: 14px;
  margin-bottom: 14px;
  border-bottom: 1px solid var(--s2s-color-border, #232b45);
}

.kvp-form__section:last-child {
  border-bottom: none;
  margin-bottom: 0;
}

.kvp-switch-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 8px 0;
}

.kvp-switch-row--primary {
  padding: 4px 0 12px;
}

.kvp-field-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.kvp-field-label {
  font-size: 13px;
  color: var(--s2s-color-text, #e6e8f0);
  line-height: 1.4;
}

.kvp-field-name {
  font-family: var(--s2s-font-mono, ui-monospace, Consolas, monospace);
  font-size: 11px;
  color: var(--s2s-color-faint, #7a839c);
  word-break: break-all;
}

.kvp-number {
  width: 100%;
}

.kvp-drawer-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
}

/* 暗色抽屉：antd Drawer 默认亮底，这里显式落到项目 token，保证暗底亮字。 */
:deep(.ant-drawer-content) {
  background: var(--s2s-color-surface, #141a2e);
}

:deep(.ant-drawer-header) {
  background: var(--s2s-color-surface-2, #1a2138);
  border-bottom: 1px solid var(--s2s-color-border, #232b45);
}

:deep(.ant-drawer-title) {
  color: var(--s2s-color-text, #e6e8f0);
  font-size: 14px;
}

:deep(.ant-drawer-close) {
  color: var(--s2s-color-muted, #8b93a7);
}

:deep(.ant-drawer-body) {
  padding: 16px 20px;
}

:deep(.ant-form-item-label > label) {
  color: var(--s2s-color-text, #e6e8f0);
}

:deep(.ant-input),
:deep(.ant-input-number),
:deep(.ant-input-affix-wrapper),
:deep(textarea.ant-input) {
  background: var(--s2s-color-bg, #0b1020);
  border-color: var(--s2s-color-border-strong, #2e3856);
  color: var(--s2s-color-text, #e6e8f0);
}

:deep(.ant-input-number-input) {
  color: var(--s2s-color-text, #e6e8f0);
}

:deep(.ant-input::placeholder),
:deep(textarea.ant-input::placeholder) {
  color: var(--s2s-color-faint, #5b6478);
}

:deep(.ant-input-number-handler-wrap) {
  background: var(--s2s-color-surface-2, #1a2138);
  border-inline-start: 1px solid var(--s2s-color-border, #232b45);
}

:deep(.ant-input-number-handler) {
  color: var(--s2s-color-muted, #8b93a7);
  border-block-end: 1px solid var(--s2s-color-border, #232b45);
}

:deep(.ant-alert-info) {
  background: color-mix(in srgb, var(--s2s-color-accent, #5b8cff) 12%, var(--s2s-color-surface-2, #1a2138));
  border: 1px solid color-mix(in srgb, var(--s2s-color-accent, #5b8cff) 35%, transparent);
}

:deep(.ant-alert-message) {
  color: var(--s2s-color-text, #e6e8f0);
  font-size: 12px;
}
</style>
