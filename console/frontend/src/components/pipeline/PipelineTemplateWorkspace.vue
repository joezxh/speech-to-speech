<script setup lang="ts">
/**
 * 模板工作台（/console/pipelines 模板 Tab，2026-12-03）。
 * 左：搜索 + 场景筛选 + 模板列表；右：头部（名称/场景/状态/动作）+ 五分区
 * （管线编排 / 全局参数 / 关联模型 / 关联服务 / 文档）。
 *
 * 写路径语义（对齐原型 pt.*）：
 * - 名称/描述/场景/画布/节点/后端切换/全局参数行编辑 → 本地 doc dirty，
 *   「保存模板」走 updateTemplate（revision CAS，强制 schema_version=2）。
 * - 模型卡片/模型参数编辑与应用推荐（model:*）→ 即时走绑定端点，
 *   响应 revision 更新本地，params 回写本地 doc.blocks[bid].settings。
 * - 服务绑定/服务参数编辑与应用推荐（service:*）→ 即时走绑定端点，不触发 revision。
 * - global:* 应用推荐带 revision，用响应 globals[].current 回写本地文档路径。
 * - 409 revision_conflict → 提示并重载。
 */
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { useToast } from '@/composables/useToast'
import { listModels, getBackend, type ModelCard } from '@/api/models'
import { pipelineApi } from '@/features/pipeline/api/pipeline'
import {
  isNameConflict,
  isRevisionConflict,
  pipelineManageApi,
  type GlobalParam,
  type ModelBinding,
  type ServiceBinding,
  type TemplateBindings,
  type TemplateDetail,
  type TemplateValidateResponse
} from '@/features/pipeline/api/pipelineManage'
import type { CatalogResponse, PipelineDocument } from '@/features/pipeline/model/types'
import type { TemplateRowVm } from '@/views/pipeline-manage.viewmodel'
import { templateDeletable } from '@/views/pipeline-manage.viewmodel'
import {
  PT_SCENES,
  TRUNK_ORDER,
  addableNodeTypes,
  attachedNodes,
  backendOptions,
  blockRole,
  clone,
  coerce,
  countCtxOff,
  defaultDoc,
  displayVal,
  docShapeOk,
  filterTemplates,
  firstPipelineName,
  groupGlobals,
  isEnvValue,
  jsonEqual,
  kpiSummary,
  nodeSpec,
  pathGet,
  pathSet,
  stageMap,
  suggestNodeId,
  targetLabel
} from '@/views/pipeline-template.viewmodel'

const props = defineProps<{
  templates: TemplateRowVm[]
  canWrite: boolean
  loading: boolean
}>()

const emit = defineEmits<{
  'apply-draft': [row: TemplateRowVm]
  delete: [row: TemplateRowVm]
  refresh: []
}>()

const { t } = useI18n()
const toast = useToast()

// ── 目录与模型卡（一次装载）────────────────────────────────────────────────
const catalog = ref<CatalogResponse | null>(null)
const cards = ref<ModelCard[]>([])

onMounted(async () => {
  try {
    const [cat, models] = await Promise.all([pipelineApi.getCatalog(), listModels()])
    catalog.value = cat
    cards.value = models.items
  } catch (err) {
    toast.push(err instanceof Error ? err.message : String(err))
  }
})

// ── 列表筛选与 KPI ─────────────────────────────────────────────────────────
const q = ref('')
const sceneFilter = ref('all')
const bindingsMap = reactive<Record<number, TemplateBindings>>({})

const filtered = computed(() => filterTemplates(props.templates, q.value, sceneFilter.value))
const kpis = computed(() => kpiSummary(props.templates, bindingsMap))

const sceneOptions = computed(() => PT_SCENES.map((k) => ({ value: k, label: t(`pipelineManage.pt.scenes.${k}`) })))

function offOf(id: number): number {
  return bindingsMap[id]?.offCount ?? 0
}

// ── 选中模板与本地工作副本 ─────────────────────────────────────────────────
const selectedId = ref<number | null>(null)
const detail = ref<TemplateDetail | null>(null)
const doc = ref<PipelineDocument | null>(null)
const name = ref('')
const desc = ref('')
const scene = ref<string>('edge')
const revision = ref(0)
const bindings = ref<TemplateBindings | null>(null)
const dirty = ref(false)
const detailLoading = ref(false)
const saving = ref(false)
const validating = ref(false)
const diag = ref<TemplateValidateResponse | null>(null)

type WsTab = 'pipeline' | 'globals' | 'models' | 'services' | 'doc'
const ws = ref<WsTab>('pipeline')
const sel = ref('')
const openBind = ref('')

const isV2 = computed(() => detail.value?.schemaVersion === 2)
const selectedRow = computed(() => props.templates.find((r) => r.id === selectedId.value) ?? null)

const wsTabs = computed(() => {
  const b = bindings.value
  const counts: Partial<Record<WsTab, string>> = {}
  if (b && doc.value) {
    const blocks = Object.keys(doc.value.blocks ?? {})
    counts.models = `${b.models.filter((m) => m.modelId).length}/${blocks.length}`
    counts.services = `${b.services.filter((s) => s.serviceId).length}/${b.services.length}`
  }
  return (['pipeline', 'globals', 'models', 'services', 'doc'] as WsTab[]).map((k) => ({
    key: k,
    label: t(`pipelineManage.pt.ws.${k}`),
    count: counts[k] ?? ''
  }))
})

let loadToken = 0
let lastLoadedId: number | null = null

async function loadSelected(id: number): Promise<void> {
  const token = ++loadToken
  lastLoadedId = id
  detailLoading.value = true
  try {
    const [d, b] = await Promise.all([pipelineManageApi.getTemplate(id), pipelineManageApi.getBindings(id)])
    if (token !== loadToken) return
    detail.value = d
    doc.value = clone(d.document ?? {})
    name.value = d.name
    desc.value = d.description
    scene.value = d.scene ?? 'edge'
    revision.value = b.revision
    bindings.value = b
    bindingsMap[id] = b
    dirty.value = false
    diag.value = null
    openBind.value = ''
    ws.value = 'pipeline'
    const sg = stageMap(doc.value)
    sel.value = sg.vad ?? Object.keys(doc.value.blocks ?? {})[0] ?? ''
  } catch (err) {
    toast.push(t('pipelineManage.error.load', { msg: err instanceof Error ? err.message : String(err) }))
  } finally {
    if (token === loadToken) detailLoading.value = false
  }
}

async function loadKpiBindings(): Promise<void> {
  const v2 = props.templates.filter((r) => r.schemaVersion === 2)
  const results = await Promise.all(
    v2.map(async (r) => {
      try {
        return [r.id, await pipelineManageApi.getBindings(r.id)] as const
      } catch {
        return null
      }
    })
  )
  for (const item of results) {
    if (item) bindingsMap[item[0]] = item[1]
  }
}

watch(
  () => props.templates,
  (rows) => {
    if (!rows.length) {
      selectedId.value = null
      lastLoadedId = null
      detail.value = null
      doc.value = null
      bindings.value = null
      return
    }
    if (selectedId.value === null || !rows.some((r) => r.id === selectedId.value)) {
      selectedId.value = rows[0].id
    }
    void loadKpiBindings()
    // 同一模板的列表刷新（保存/另存后）不重置本地工作副本与未保存编辑。
    if (selectedId.value !== null && selectedId.value !== lastLoadedId) void loadSelected(selectedId.value)
  },
  { immediate: true }
)

function selectTemplate(id: number): void {
  if (id === selectedId.value) return
  selectedId.value = id
  void loadSelected(id)
}

function touch(): void {
  dirty.value = true
  diag.value = null
}

function errText(err: unknown): string {
  return err instanceof Error ? err.message : String(err)
}

// ── 绑定响应采纳（选择性回写本地文档，避免覆盖未保存的本地编辑）────────────
function adoptBindings(resp: TemplateBindings, scope: { models?: string[] | 'all'; globals?: boolean }): void {
  bindings.value = resp
  revision.value = resp.revision
  if (selectedId.value !== null) bindingsMap[selectedId.value] = resp
  if (!doc.value) return
  const next = clone(doc.value)
  if (scope.models) {
    for (const m of resp.models) {
      if (scope.models === 'all' || scope.models.includes(m.blockId)) {
        const block = next.blocks?.[m.blockId]
        if (block) block.settings = clone(m.params)
      }
    }
  }
  if (scope.globals) {
    for (const g of resp.globals) pathSet(next, g.path, clone(g.current))
  }
  doc.value = next
}

async function handleWriteError(err: unknown): Promise<void> {
  if (isRevisionConflict(err)) {
    toast.push(t('pipelineManage.pt.conflict'))
    if (selectedId.value !== null) await loadSelected(selectedId.value)
  } else if (isNameConflict(err)) {
    toast.push(t('pipelineManage.error.nameConflict'))
  } else {
    toast.push(errText(err))
  }
}

// ── 头部动作：保存 / 校验 / 用作草稿 / 删除 ────────────────────────────────
async function save(): Promise<void> {
  if (!props.canWrite || !doc.value || selectedId.value === null || !name.value.trim()) return
  saving.value = true
  try {
    const document = { ...clone(doc.value), schema_version: 2 }
    const resp = await pipelineManageApi.updateTemplate(selectedId.value, {
      name: name.value.trim(),
      description: desc.value,
      document,
      revision: revision.value,
      scene: scene.value
    })
    revision.value = resp.revision
    dirty.value = false
    toast.push(t('pipelineManage.pt.saved', { name: resp.name }))
    const b = await pipelineManageApi.getBindings(selectedId.value)
    adoptBindings(b, { models: 'all', globals: true })
    emit('refresh')
  } catch (err) {
    await handleWriteError(err)
  } finally {
    saving.value = false
  }
}

async function runValidate(): Promise<void> {
  if (!doc.value) return
  validating.value = true
  try {
    diag.value = await pipelineManageApi.validateTemplate({ document: clone(doc.value) })
    ws.value = 'doc'
  } catch (err) {
    toast.push(errText(err))
  } finally {
    validating.value = false
  }
}

const diagSummary = computed(() => {
  const d = diag.value
  if (!d) return null
  const errors = d.diagnostics.filter((x) => x.level === 'error').length
  return { errors, warnings: d.diagnostics.length - errors, ok: d.ok, mode: d.mode }
})

function openApply(): void {
  if (selectedRow.value) emit('apply-draft', selectedRow.value)
}

function openDelete(): void {
  if (selectedRow.value && templateDeletable(selectedRow.value)) emit('delete', selectedRow.value)
}

async function copyJson(): Promise<void> {
  if (!doc.value) return
  try {
    await navigator.clipboard.writeText(JSON.stringify(doc.value, null, 2))
    toast.push(t('pipelineManage.pt.copied'))
  } catch {
    toast.push(t('pipelineManage.pt.copy'))
  }
}

// ── ① 管线编排：画布 + 检视器 ──────────────────────────────────────────────
const trunkCols = computed(() => {
  const d = doc.value
  if (!d) return []
  const sg = stageMap(d)
  return TRUNK_ORDER.map((role) => {
    const bid = sg[role] ?? ''
    const block = d.blocks?.[bid]
    const model = bindings.value?.models.find((m) => m.blockId === bid)
    return {
      role,
      bid,
      backend: String(block?.backend ?? '—'),
      modelId: model?.modelId ?? null,
      // 环节连通状态（启动期采集）：缺失按 offline 渲染。
      status: model?.status === 'online' ? 'online' : 'offline',
      nodes: bid ? attachedNodes(d, bid) : []
    }
  })
})

const instances = computed(() => (doc.value ? pathGet(doc.value, ['pipelines', '*', 'num_pipelines']) : null))

const selNode = computed(() => (doc.value && sel.value ? doc.value.nodes?.[sel.value] : undefined))
const selBlock = computed(() => (doc.value && sel.value ? doc.value.blocks?.[sel.value] : undefined))
const selNodeSpec = computed(() => (selNode.value ? nodeSpec(catalog.value, String(selNode.value.type ?? '')) : null))
const selModel = computed(() => bindings.value?.models.find((m) => m.blockId === sel.value) ?? null)

const attachOptions = computed(() => {
  if (!selNodeSpec.value || !doc.value) return []
  const sg = stageMap(doc.value)
  return selNodeSpec.value.anchors
    .filter((a) => sg[a[0]])
    .map((a) => ({ value: `${sg[a[0]]}:${a[1]}`, label: `${a[0]} · ${a[1]}` }))
})

const attachValue = computed(() => {
  const attach = selNode.value?.attach as { node?: string; point?: string } | undefined
  return attach?.node ? `${attach.node}:${attach.point ?? ''}` : undefined
})

const backendOpts = computed(() => {
  if (!selBlock.value) return []
  return backendOptions(catalog.value, String(selBlock.value.kind ?? '')).map((b) => ({
    value: b.name,
    label: b.vramMb != null ? `${b.name} · ${b.vramMb} MB` : b.name
  }))
})

function selectCanvas(id: string): void {
  sel.value = id
}

function markDocEdit(): void {
  touch()
}

async function switchBackend(bid: string, backend: string): Promise<void> {
  if (!doc.value || !props.canWrite) return
  const block = doc.value.blocks?.[bid]
  if (!block || block.backend === backend) return
  const kind = String(block.kind ?? '')
  block.backend = backend
  // 重置 settings 为新后端 schema 默认值（裸键），并清空本地模型/服务绑定展示。
  const settings: Record<string, unknown> = {}
  try {
    const detail = await getBackend(`${kind}.${backend}`)
    for (const [fullKey, spec] of Object.entries(detail.paramSchema ?? {})) {
      const rk = fullKey.includes('.') ? fullKey.split('.', 2)[1] : fullKey
      const s = spec as { default?: unknown }
      if (s.default !== null && s.default !== undefined) settings[rk] = clone(s.default)
    }
  } catch {
    // 后端目录不可达时保留空 settings，保存后由 sync_bindings 重建。
  }
  block.settings = settings
  const b = bindings.value
  if (b) {
    const m = b.models.find((x) => x.blockId === bid)
    if (m) {
      m.modelId = null
      m.card = null
      m.params = clone(settings)
      m.recommended = {}
      m.fields = []
      m.offCount = 0
    }
    const s = b.services.find((x) => x.target === bid)
    if (s) {
      s.serviceId = null
      s.service = null
      s.params = {}
      s.recommended = {}
      s.candidates = []
      s.offCount = 0
    }
  }
  touch()
  toast.push(t('pipelineManage.pt.backendSwitched', { b: bid }))
}

function setNodeEnabled(id: string, val: string): void {
  const node = doc.value?.nodes?.[id]
  if (!node) return
  node.enabled = val === '1'
  touch()
}

function setNodeAttach(id: string, val: string): void {
  const node = doc.value?.nodes?.[id]
  if (!node) return
  const [bid, point] = val.split(':')
  node.attach = { node: bid, point }
  touch()
}

function setNodeFailure(id: string, val: string): void {
  const node = doc.value?.nodes?.[id]
  if (!node) return
  node.on_failure = val || null
  touch()
}

// 节点 settings：通用键值编辑（引擎目录不提供 settingsSchema）。
const nodeDraftKey = ref('')
const nodeDraftValue = ref('')

function parseSettingValue(raw: string): unknown {
  const trimmed = raw.trim()
  if (trimmed === '') return ''
  if (trimmed === 'true') return true
  if (trimmed === 'false') return false
  if (trimmed === 'null') return null
  if (/^-?\d+(\.\d+)?$/.test(trimmed)) return Number(trimmed)
  try {
    return JSON.parse(trimmed)
  } catch {
    return raw
  }
}

function settingInputValue(v: unknown): string {
  if (v === undefined || v === null) return ''
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

function commitNodeSetting(id: string, key: string, raw: string): void {
  const node = doc.value?.nodes?.[id]
  if (!node) return
  const settings = { ...(node.settings ?? {}) }
  if (isEnvValue(settings[key])) return
  settings[key] = parseSettingValue(raw)
  node.settings = settings
  touch()
}

function removeNodeSetting(id: string, key: string): void {
  const node = doc.value?.nodes?.[id]
  if (!node?.settings) return
  const settings = { ...node.settings }
  delete settings[key]
  node.settings = settings
  touch()
}

function addNodeSetting(id: string): void {
  const key = nodeDraftKey.value.trim()
  const node = doc.value?.nodes?.[id]
  if (!key || !node) return
  if (key in (node.settings ?? {})) {
    toast.push(t('pipeline.inspector.keyExists'))
    return
  }
  node.settings = { ...(node.settings ?? {}), [key]: parseSettingValue(nodeDraftValue.value) }
  nodeDraftKey.value = ''
  nodeDraftValue.value = ''
  touch()
}

function removeNode(id: string): void {
  if (!doc.value?.nodes?.[id]) return
  const attach = doc.value.nodes[id].attach as { node?: string } | undefined
  delete doc.value.nodes[id]
  sel.value = attach?.node ?? stageMap(doc.value).vad ?? ''
  touch()
}

// 添加节点模态框
const addNodeOpen = ref(false)
const addNodeAnchor = ref('')
const addNodeRole = ref('')
const addableTypes = computed(() => addableNodeTypes(catalog.value, addNodeRole.value))

function openAddNode(bid: string): void {
  if (!doc.value || !props.canWrite) return
  addNodeAnchor.value = bid
  addNodeRole.value = blockRole(doc.value, bid)
  addNodeOpen.value = true
}

function addNode(type: string): void {
  if (!doc.value) return
  const spec = nodeSpec(catalog.value, type)
  if (!spec) return
  const id = suggestNodeId(type, doc.value)
  const point = spec.anchors.find((a) => a[0] === addNodeRole.value)?.[1] ?? 'post'
  doc.value.nodes = doc.value.nodes ?? {}
  doc.value.nodes[id] = {
    type,
    enabled: spec.impl !== 'placeholder',
    attach: { node: addNodeAnchor.value, point },
    settings: {},
    on_failure: spec.runtime_failure[0] ?? null
  }
  addNodeOpen.value = false
  sel.value = id
  touch()
}

// ── ② 全局参数 ─────────────────────────────────────────────────────────────
const globalGroups = computed(() => groupGlobals(bindings.value?.globals ?? []))

function globalPathLabel(g: GlobalParam): string {
  const pname = doc.value ? firstPipelineName(doc.value) : null
  return g.path.map((x) => (x === '*' ? (pname ?? '*') : x)).join('.')
}

function commitGlobal(g: GlobalParam, raw: string): void {
  if (!doc.value || !props.canWrite) return
  const value = coerce(raw, g.type)
  pathSet(doc.value, g.path, value)
  g.current = value
  g.off = !jsonEqual(value, g.recommended)
  touch()
}

// ── ③ 关联模型 ─────────────────────────────────────────────────────────────
const vramPct = computed(() => {
  const v = bindings.value?.vram
  if (!v || !v.budgetGb) return 0
  return Math.min(100, (v.totalGb / v.budgetGb) * 100)
})

function cardOptions(m: ModelBinding): Array<{ value: string; label: string }> {
  return cards.value
    .filter((c) => c.backendName === m.backendKey)
    .map((c) => ({ value: c.modelId, label: c.modelId }))
}

function toggleBind(key: string): void {
  openBind.value = openBind.value === key ? '' : key
}

async function putModel(m: ModelBinding, modelId: string | null, params: Record<string, unknown>): Promise<void> {
  if (selectedId.value === null || !props.canWrite) return
  try {
    const resp = await pipelineManageApi.putModelBinding(selectedId.value, m.blockId, {
      modelId,
      params,
      revision: revision.value
    })
    adoptBindings(resp, { models: [m.blockId] })
  } catch (err) {
    await handleWriteError(err)
  }
}

function commitModelParam(m: ModelBinding, rk: string, raw: string, type: string): void {
  void putModel(m, m.modelId, { ...m.params, [rk]: coerce(raw, type) })
}

function selectModelCard(m: ModelBinding, modelId: string | null): void {
  void putModel(m, modelId || null, m.params)
}

// ── ④ 关联服务 ─────────────────────────────────────────────────────────────
function serviceLabel(s: ServiceBinding): string {
  return s.target === '@process' ? t('pipelineManage.pt.svc.process') : targetLabel(doc.value ?? {}, s.target)
}

function serviceEndpoint(s: ServiceBinding): string {
  if (!s.service) return '—'
  return s.service.endpoint ?? (s.service.port != null ? `http://127.0.0.1:${s.service.port}` : '—')
}

function serviceParamFields(s: ServiceBinding): Array<{ rk: string; type: string }> {
  return Object.keys(s.recommended).map((rk) => {
    const v = s.recommended[rk]
    const type = typeof v === 'boolean' ? 'bool' : typeof v === 'number' ? (Number.isInteger(v) ? 'int' : 'float') : 'string'
    return { rk, type }
  })
}

async function putService(s: ServiceBinding, serviceId: string | null, params: Record<string, unknown>): Promise<void> {
  if (selectedId.value === null || !props.canWrite) return
  try {
    const resp = await pipelineManageApi.putServiceBinding(selectedId.value, s.target, { serviceId, params })
    adoptBindings(resp, {})
  } catch (err) {
    await handleWriteError(err)
  }
}

function selectService(s: ServiceBinding, serviceId: string | null): void {
  void putService(s, serviceId || null, {})
}

function commitServiceParam(s: ServiceBinding, rk: string, raw: string, type: string): void {
  void putService(s, s.serviceId, { ...s.params, [rk]: coerce(raw, type) })
}

// ── 应用推荐（model:* / service:* / global:* / 单行）────────────────────────
async function applyReco(ctx: string): Promise<void> {
  if (selectedId.value === null || !props.canWrite) return
  const n = countCtxOff(bindings.value, ctx)
  const touchesDoc = ctx.startsWith('model:') || ctx === 'global:*'
  try {
    const resp = await pipelineManageApi.applyRecommended(selectedId.value, {
      ctx,
      revision: touchesDoc ? revision.value : undefined
    })
    adoptBindings(resp, {
      models: ctx.startsWith('model:') ? (ctx === 'model:*' ? 'all' : [ctx.slice(6)]) : undefined,
      globals: ctx === 'global:*'
    })
    toast.push(t('pipelineManage.pt.applied', { n }))
  } catch (err) {
    await handleWriteError(err)
  }
}

// ── 参数表通用展示 ─────────────────────────────────────────────────────────
function paramInputValue(v: unknown): string {
  return v === undefined || v === null ? '' : String(v)
}

function effectiveValue(params: Record<string, unknown>, rk: string, def: unknown): unknown {
  return rk in params ? params[rk] : def
}

function fieldDiff(cur: unknown, reco: Record<string, unknown>, rk: string): boolean {
  return rk in reco && !jsonEqual(cur, reco[rk])
}

function reasonText(reason: string): string {
  const key = `pipelineManage.pt.reason.${reason}`
  const translated = t(key)
  return translated === key ? reason : translated
}

function inputCommit(handler: (raw: string) => void): (e: Event) => void {
  return (e: Event) => handler((e.target as HTMLInputElement).value)
}

// ── 文档 JSON 编辑模态框 ───────────────────────────────────────────────────
const jsonOpen = ref(false)
const jsonText = ref('')
const jsonError = ref<string | null>(null)

function openJson(): void {
  if (!doc.value) return
  jsonText.value = JSON.stringify(doc.value, null, 2)
  jsonError.value = null
  jsonOpen.value = true
}

function saveJson(): void {
  let parsed: unknown
  try {
    parsed = JSON.parse(jsonText.value)
  } catch (err) {
    jsonError.value = t('pipelineManage.pt.docInvalid', { msg: errText(err) })
    return
  }
  if (!docShapeOk(parsed)) {
    jsonError.value = t('pipelineManage.pt.docShape')
    return
  }
  doc.value = { ...parsed, schema_version: 2 }
  jsonOpen.value = false
  touch()
  ws.value = 'doc'
  toast.push(t('pipelineManage.pt.docSaved'))
}

// ── 新增模板模态框 ─────────────────────────────────────────────────────────
const createOpen = ref(false)
const createForm = reactive({ name: '', description: '', scene: 'edge', from: 0 })
const createError = ref<string | null>(null)
const creating = ref(false)

const createFromOptions = computed(() => [
  { value: 0, label: t('pipelineManage.pt.newBlank') },
  ...props.templates.filter((r) => r.schemaVersion === 2).map((r) => ({ value: r.id, label: r.name }))
])

function openCreate(): void {
  createForm.name = ''
  createForm.description = ''
  createForm.scene = 'edge'
  createForm.from = 0
  createError.value = null
  createOpen.value = true
}

async function submitCreate(): Promise<void> {
  if (!createForm.name.trim()) {
    createError.value = t('pipelineManage.form.nameRequired')
    return
  }
  creating.value = true
  createError.value = null
  try {
    let document: PipelineDocument = defaultDoc()
    if (createForm.from) {
      const src = await pipelineManageApi.getTemplate(createForm.from)
      document = clone(src.document ?? defaultDoc())
    }
    const resp = await pipelineManageApi.createTemplate({
      name: createForm.name.trim(),
      description: createForm.description,
      document: { ...document, schema_version: 2 },
      scene: createForm.scene
    })
    createOpen.value = false
    toast.push(t('pipelineManage.pt.saved', { name: resp.name }))
    selectedId.value = resp.id
    emit('refresh')
  } catch (err) {
    if (isNameConflict(err)) createError.value = t('pipelineManage.error.nameConflict')
    else createError.value = errText(err)
  } finally {
    creating.value = false
  }
}

defineExpose({ openCreate })
</script>

<template>
  <div class="pt">
    <!-- KPI -->
    <div class="pt__kpis">
      <div class="pt__kpi">
        <div class="pt__kpi-label">{{ t('pipelineManage.pt.kpi.templates') }}</div>
        <div class="pt__kpi-value">{{ kpis.templates }}</div>
        <div class="pt__kpi-sub">{{ t('pipelineManage.pt.kpi.scenes') }}: {{ kpis.scenes }}</div>
      </div>
      <div class="pt__kpi">
        <div class="pt__kpi-label">{{ t('pipelineManage.pt.kpi.models') }}</div>
        <div class="pt__kpi-value">{{ kpis.models }}</div>
        <div class="pt__kpi-sub">mdl_registry</div>
      </div>
      <div class="pt__kpi">
        <div class="pt__kpi-label">{{ t('pipelineManage.pt.kpi.services') }}</div>
        <div class="pt__kpi-value">{{ kpis.services }}</div>
        <div class="pt__kpi-sub">mdl_service</div>
      </div>
      <div class="pt__kpi">
        <div class="pt__kpi-label">{{ t('pipelineManage.pt.kpi.drift') }}</div>
        <div class="pt__kpi-value">{{ kpis.drift }}</div>
        <div class="pt__kpi-sub">{{ t('pipelineManage.pt.kpi.driftSub') }}</div>
      </div>
    </div>

    <div class="pt__wrap">
      <!-- 左：搜索 + 场景 + 列表 -->
      <div class="pt__left">
        <div class="pt__left-head">
          <a-input v-model:value="q" :placeholder="t('pipelineManage.pt.search')" allow-clear class="pt__search" />
          <a-button v-if="canWrite" type="primary" size="small" @click="openCreate">{{ t('pipelineManage.pt.new') }}</a-button>
        </div>
        <div class="pt__chips">
          <button
            v-for="k in ['all', ...PT_SCENES]"
            :key="k"
            class="pt__chip"
            :class="{ 'pt__chip--active': sceneFilter === k }"
            @click="sceneFilter = k"
          >
            {{ k === 'all' ? t('common.all') : t(`pipelineManage.pt.scenes.${k}`) }}
          </button>
        </div>
        <a-spin :spinning="loading">
          <div class="pt__list">
            <div
              v-for="row in filtered"
              :key="row.id"
              class="pt__item"
              :class="{ 'pt__item--sel': row.id === selectedId }"
              @click="selectTemplate(row.id)"
            >
              <div class="pt__item-name">{{ row.name }}</div>
              <div class="pt__item-desc">{{ row.description }}</div>
              <div class="pt__item-tags">
                <a-tag v-if="row.scene" color="blue">{{ t(`pipelineManage.pt.scenes.${row.scene}`) }}</a-tag>
                <a-tag :color="row.schemaVersion === 2 ? 'default' : 'orange'">v{{ row.schemaVersion }}</a-tag>
                <a-tag v-if="row.usageKind === 'referenced'">
                  {{ t('pipelineManage.usage.versions', { v: row.usage.profiles.length, m: row.usage.machineCount }) }}
                </a-tag>
                <a-tag v-else color="orange">{{ t('pipelineManage.usage.unreferenced') }}</a-tag>
                <a-tag v-if="offOf(row.id)" color="warning">{{ t('pipelineManage.pt.reco.diff', { n: offOf(row.id) }) }}</a-tag>
              </div>
            </div>
            <p v-if="!filtered.length" class="pt__note">{{ t('pipelineManage.pt.noresults') }}</p>
          </div>
        </a-spin>
      </div>

      <!-- 右：工作台 -->
      <div class="pt__right">
        <a-spin :spinning="detailLoading">
          <div v-if="!detail" class="pt__empty muted">{{ t('pipelineManage.pt.noresults') }}</div>
          <div v-else-if="!isV2" class="pt__legacy">
            <h3>{{ detail.name }} <a-tag color="warning">v{{ detail.schemaVersion }}</a-tag></h3>
            <a-alert type="warning" :message="t('pipelineManage.pt.schemaLegacy')" show-icon />
          </div>
          <div v-else class="pt__ws">
            <!-- 头部 -->
            <div class="pt__head">
              <a-input v-model:value="name" :disabled="!canWrite" class="pt__name" @change="markDocEdit" />
              <a-select
                v-model:value="scene"
                :options="sceneOptions"
                :disabled="!canWrite"
                class="pt__scene"
                @change="markDocEdit"
              />
              <a-tag v-if="bindings?.offCount" color="warning">{{ t('pipelineManage.pt.reco.diff', { n: bindings.offCount }) }}</a-tag>
              <a-tag v-else color="success">{{ t('pipelineManage.pt.reco.equal') }}</a-tag>
              <a-tag v-if="dirty" color="orange">{{ t('pipelineManage.pt.dirty') }}</a-tag>
              <span class="pt__spacer" />
              <a-button size="small" :loading="validating" @click="runValidate">{{ t('pipelineManage.pt.validate') }}</a-button>
              <a-button size="small" @click="openJson">{{ t('pipelineManage.form.doc') }}</a-button>
              <a-button v-if="canWrite" size="small" @click="openApply">{{ t('pipelineManage.action.applyDraft') }}</a-button>
              <a-button v-if="canWrite" size="small" danger :disabled="!selectedRow || !templateDeletable(selectedRow)" @click="openDelete">
                {{ t('common.delete') }}
              </a-button>
              <a-button v-if="canWrite" size="small" type="primary" :loading="saving" :disabled="!dirty && !name" @click="save">
                {{ t('pipelineManage.pt.save') }}
              </a-button>
              <a-input v-model:value="desc" :disabled="!canWrite" :placeholder="t('pipelineManage.form.desc')" class="pt__desc" @change="markDocEdit" />
            </div>

            <!-- 分区 tabs -->
            <div class="pt__tabs" role="tablist">
              <button
                v-for="tab in wsTabs"
                :key="tab.key"
                class="pt__tab"
                :class="{ 'pt__tab--active': ws === tab.key }"
                role="tab"
                :aria-selected="ws === tab.key"
                @click="ws = tab.key"
              >
                {{ tab.label }}<span v-if="tab.count" class="pt__tab-cnt">{{ tab.count }}</span>
              </button>
            </div>
            <p class="pt__hint">{{ t(`pipelineManage.pt.ws.hint.${ws}`) }}</p>

            <!-- ① 管线编排 -->
            <div v-if="ws === 'pipeline'" class="pt__grid2">
              <div class="pt__canvas">
                <div class="pt__cols">
                  <template v-for="(col, i) in trunkCols" :key="col.role">
                    <div class="pt__col">
                      <div class="pt__slot">
                        <div
                          class="pt__node pt__node--trunk"
                          :class="{ 'pt__node--sel': sel === col.bid }"
                          @click="selectCanvas(col.bid)"
                        >
                          <div class="pt__node-name">
                            <i
                              class="pt__st-dot"
                              :class="col.status === 'online' ? 'pt__st-dot--on' : 'pt__st-dot--off'"
                              :title="col.status === 'online' ? t('pipelineManage.pt.stageStatus.online') : t('pipelineManage.pt.stageStatus.offline')"
                            />{{ col.role.toUpperCase() }}
                          </div>
                          <div class="pt__node-sub">
                            {{ col.backend }}<template v-if="col.modelId"><br />{{ col.modelId }}</template>
                          </div>
                        </div>
                        <a-button v-if="canWrite" size="small" class="pt__add" @click="openAddNode(col.bid)">
                          + {{ t('pipelineManage.pt.node.add') }}
                        </a-button>
                      </div>
                      <template v-if="col.nodes.length">
                        <div class="pt__arrow"><b>↳</b>{{ t('pipelineManage.pt.attach') }}</div>
                        <div class="pt__slot pt__slot--below">
                          <div
                            v-for="n in col.nodes"
                            :key="n.id"
                            class="pt__node"
                            :class="{ 'pt__node--sel': sel === n.id, 'pt__node--off': !n.enabled }"
                            @click="selectCanvas(n.id)"
                          >
                            <div class="pt__node-name">{{ n.id }}</div>
                            <div class="pt__node-sub">{{ n.type }}</div>
                          </div>
                        </div>
                      </template>
                    </div>
                    <div v-if="i < trunkCols.length - 1" class="pt__arrow"><b>→</b></div>
                  </template>
                </div>
                <div class="pt__legend muted small">
                  <span>{{ t('pipelineManage.pt.legend.trunk') }}</span>
                  <span>{{ t('pipelineManage.pt.legend.attach') }}</span>
                  <span>{{ t('pipelineManage.pt.instances') }}: <b class="mono">{{ displayVal(instances) }}</b></span>
                </div>
              </div>

              <!-- 检视器 -->
              <div class="pt__insp">
                <template v-if="selNode">
                  <h4>{{ sel }} <a-tag color="blue">{{ selNode.type }}</a-tag></h4>
                  <div class="pt__field">
                    <label>{{ t('pipelineManage.pt.enabled') }}</label>
                    <a-select
                      :value="selNode.enabled !== false ? '1' : '0'"
                      :disabled="!canWrite"
                      size="small"
                      :options="[
                        { value: '1', label: t('pipelineManage.pt.node.enabled') },
                        { value: '0', label: t('pipelineManage.pt.node.disabled') }
                      ]"
                      @change="(v: unknown) => setNodeEnabled(sel, String(v))"
                    />
                  </div>
                  <div class="pt__field">
                    <label>{{ t('pipelineManage.pt.attach') }}</label>
                    <a-select
                      :value="attachValue"
                      :options="attachOptions"
                      :disabled="!canWrite"
                      size="small"
                      @change="(v: unknown) => setNodeAttach(sel, String(v))"
                    />
                  </div>
                  <div v-if="selNodeSpec?.runtime_failure?.length" class="pt__field">
                    <label>{{ t('pipelineManage.pt.onfailure') }}</label>
                    <a-select
                      :value="(selNode.on_failure as string) || undefined"
                      :options="selNodeSpec.runtime_failure.map((p) => ({ value: p, label: p }))"
                      :disabled="!canWrite"
                      size="small"
                      allow-clear
                      @change="(v: unknown) => setNodeFailure(sel, v ? String(v) : '')"
                    />
                  </div>
                  <div class="pt__field">
                    <label>{{ t('pipeline.inspector.settings') }}</label>
                    <div v-for="(v, k) in selNode.settings ?? {}" :key="k" class="pt__kv">
                      <span class="mono small pt__kv-key">{{ k }}</span>
                      <span v-if="isEnvValue(v)" class="mono small">{{ displayVal(v) }}</span>
                      <a-input
                        v-else
                        :value="settingInputValue(v)"
                        :disabled="!canWrite"
                        size="small"
                        class="mono"
                        @blur="inputCommit((raw) => commitNodeSetting(sel, String(k), raw))"
                        @press-enter="inputCommit((raw) => commitNodeSetting(sel, String(k), raw))"
                      />
                      <a-button v-if="canWrite && !isEnvValue(v)" size="small" type="text" danger @click="removeNodeSetting(sel, String(k))">×</a-button>
                    </div>
                    <div v-if="canWrite" class="pt__kv">
                      <a-input v-model:value="nodeDraftKey" :placeholder="t('pipeline.inspector.key')" size="small" class="mono" />
                      <a-input v-model:value="nodeDraftValue" :placeholder="t('pipeline.inspector.value')" size="small" class="mono" />
                      <a-button size="small" @click="addNodeSetting(sel)">{{ t('pipeline.inspector.addField') }}</a-button>
                    </div>
                  </div>
                  <a-button v-if="canWrite" size="small" danger @click="removeNode(sel)">{{ t('pipelineManage.pt.remove') }}</a-button>
                </template>
                <template v-else-if="selBlock">
                  <h4>{{ blockRole(doc!, sel).toUpperCase() }} <span class="mono muted">{{ sel }}</span></h4>
                  <div class="pt__field">
                    <label>{{ t('pipelineManage.pt.col.backend') }}</label>
                    <a-select
                      :value="(selBlock.backend as string) || undefined"
                      :options="backendOpts"
                      :disabled="!canWrite"
                      size="small"
                      @change="(v: unknown) => switchBackend(sel, String(v))"
                    />
                  </div>
                  <div class="pt__field">
                    <label>{{ t('pipelineManage.pt.col.model') }}</label>
                    <span class="mono small">{{ selModel?.modelId ?? (selBlock.kind === 'vad' ? t('pipelineManage.pt.noCard') : t('pipelineManage.pt.unbound')) }}</span>
                  </div>
                  <div class="pt__field">
                    <label>{{ t('pipelineManage.pt.col.params') }}</label>
                    <span class="mono small">{{ Object.keys(selBlock.settings ?? {}).length }}</span>
                  </div>
                  <p class="muted small">{{ t('pipelineManage.pt.inspParamsHint') }}</p>
                  <a-button size="small" @click="ws = 'models'">{{ t('pipelineManage.pt.ws.models') }} →</a-button>
                </template>
                <p v-else class="muted">—</p>
              </div>
            </div>

            <!-- ② 全局参数 -->
            <div v-else-if="ws === 'globals'" class="pt__pane">
              <div class="pt__pane-head">
                <h3>{{ t('pipelineManage.pt.ws.globals') }}</h3>
                <span class="pt__spacer" />
                <a-button v-if="canWrite" size="small" type="primary" @click="applyReco('global:*')">{{ t('pipelineManage.pt.apply.all') }}</a-button>
              </div>
              <div class="pt__tscroll">
                <table class="pt__tbl">
                  <thead>
                    <tr>
                      <th>{{ t('pipelineManage.pt.col.field') }}</th>
                      <th>{{ t('pipelineManage.pt.col.type') }}</th>
                      <th>{{ t('pipelineManage.pt.col.cur') }}</th>
                      <th>{{ t('pipelineManage.pt.col.reco') }}</th>
                      <th>{{ t('pipelineManage.pt.col.def') }}</th>
                      <th>{{ t('pipelineManage.pt.col.effect') }}</th>
                      <th>{{ t('pipelineManage.pt.col.source') }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <template v-for="grp in globalGroups" :key="grp.group">
                      <tr class="pt__ghead"><td colspan="7">{{ t(`pipelineManage.pt.group.${grp.group}`) }}</td></tr>
                      <tr v-for="g in grp.rows" :key="g.key" :class="{ 'pt__diff': g.off }">
                        <td class="mono">
                          <b>{{ g.key }}</b>
                          <div class="pt__help">{{ t(`pipelineManage.pt.g.${g.key}`) }}</div>
                        </td>
                        <td class="mono">{{ g.type }}</td>
                        <td>
                          <a-select
                            v-if="g.choices"
                            :value="g.current == null ? undefined : String(g.current)"
                            :options="g.choices.map((x) => ({ value: x, label: x }))"
                            :disabled="!canWrite"
                            size="small"
                            class="pt__in"
                            @change="(v: unknown) => commitGlobal(g, String(v))"
                          />
                          <a-select
                            v-else-if="g.type === 'bool'"
                            :value="g.current ? 'true' : 'false'"
                            :options="[{ value: 'true', label: 'true' }, { value: 'false', label: 'false' }]"
                            :disabled="!canWrite"
                            size="small"
                            class="pt__in"
                            @change="(v: unknown) => commitGlobal(g, String(v))"
                          />
                          <a-input
                            v-else
                            :value="paramInputValue(g.current)"
                            :disabled="!canWrite"
                            size="small"
                            class="pt__in mono"
                            @blur="inputCommit((raw) => commitGlobal(g, raw))"
                            @press-enter="inputCommit((raw) => commitGlobal(g, raw))"
                          />
                        </td>
                        <td class="mono">{{ displayVal(g.recommended) }}</td>
                        <td class="mono">{{ displayVal(g.default) }}</td>
                        <td><a-tag color="orange">{{ t(`pipelineManage.pt.effect.${g.effect}`) }}</a-tag></td>
                        <td class="mono">
                          {{ globalPathLabel(g) }}
                          <div v-if="g.compute" class="pt__help">{{ t('pipelineManage.pt.reason.compute') }}</div>
                        </td>
                      </tr>
                    </template>
                  </tbody>
                </table>
              </div>
            </div>

            <!-- ③ 关联模型 -->
            <div v-else-if="ws === 'models'" class="pt__pane">
              <div class="pt__pane-head">
                <h3>{{ t('pipelineManage.pt.ws.models') }}</h3>
                <div class="pt__vram">
                  <span>{{ t('pipelineManage.pt.vram.total') }} <b class="mono">{{ bindings?.vram.totalGb ?? 0 }} GB</b></span>
                  <div class="pt__vram-bar">
                    <i :style="{ width: `${vramPct}%`, background: (bindings?.vram.totalGb ?? 0) > (bindings?.vram.budgetGb ?? 80) ? 'var(--s2s-color-danger)' : undefined }" />
                  </div>
                  <span class="mono muted small">{{ t('pipelineManage.pt.vram.budget', { g: bindings?.vram.budgetGb ?? 80 }) }}</span>
                </div>
                <span class="pt__spacer" />
                <a-button v-if="canWrite" size="small" type="primary" @click="applyReco('model:*')">{{ t('pipelineManage.pt.apply.all') }}</a-button>
              </div>
              <div class="pt__tscroll">
                <table class="pt__tbl">
                  <thead>
                    <tr>
                      <th>{{ t('pipelineManage.pt.col.block') }}</th>
                      <th>{{ t('pipelineManage.pt.col.backend') }}</th>
                      <th>{{ t('pipelineManage.pt.col.model') }}</th>
                      <th>{{ t('pipelineManage.pt.col.vram') }}</th>
                      <th>{{ t('pipelineManage.pt.col.params') }}</th>
                      <th>{{ t('pipelineManage.pt.col.status') }}</th>
                      <th>{{ t('common.actions') }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <template v-for="m in bindings?.models ?? []" :key="m.blockId">
                      <tr class="pt__bind" :class="{ 'pt__bind--sel': openBind === `model:${m.blockId}` }" @click="toggleBind(`model:${m.blockId}`)">
                        <td class="mono"><b>{{ m.blockId }}</b><div class="pt__help">{{ m.kind }}</div></td>
                        <td class="mono">{{ m.backend }}</td>
                        <td>
                          <template v-if="m.card">
                            {{ m.card.name }}
                            <span
                              class="pt__st"
                              :class="m.status === 'online' ? 'pt__st--on' : 'pt__st--off'"
                              :title="m.status === 'online' ? t('pipelineManage.pt.stageStatus.online') : t('pipelineManage.pt.stageStatus.offline')"
                            ><i class="pt__st-dot" />{{ m.status === 'online' ? t('pipelineManage.pt.stageStatus.online') : t('pipelineManage.pt.stageStatus.offline') }}</span>
                            <div class="pt__help mono">{{ m.card.modelId }}</div>
                          </template>
                          <span v-else class="muted">{{ m.kind === 'vad' ? t('pipelineManage.pt.noCard') : t('pipelineManage.pt.unbound') }}</span>
                        </td>
                        <td class="mono">{{ m.card?.minVramGb != null ? `${m.card.minVramGb} GB` : '—' }}</td>
                        <td class="mono">{{ m.fields.length }}</td>
                        <td>
                          <a-tag v-if="m.offCount" color="warning">{{ t('pipelineManage.pt.reco.diff', { n: m.offCount }) }}</a-tag>
                          <a-tag v-else color="success">{{ t('pipelineManage.pt.reco.equal') }}</a-tag>
                        </td>
                        <td @click.stop>
                          <a-select
                            v-if="m.kind !== 'vad'"
                            :value="m.modelId ?? undefined"
                            :options="cardOptions(m)"
                            :placeholder="t('pipelineManage.pt.unbound')"
                            :disabled="!canWrite"
                            size="small"
                            allow-clear
                            class="pt__model-sel"
                            @change="(v: unknown) => selectModelCard(m, v ? String(v) : null)"
                          />
                          <a-button
                            v-if="canWrite"
                            size="small"
                            :disabled="!m.modelId && m.kind !== 'vad'"
                            @click="applyReco(`model:${m.blockId}`)"
                          >
                            {{ t('pipelineManage.pt.apply.reco') }}
                          </a-button>
                        </td>
                      </tr>
                      <tr v-if="openBind === `model:${m.blockId}`" class="pt__subrow">
                        <td colspan="7">
                          <div class="pt__reason muted small">
                            {{ t('pipelineManage.pt.reason.why') }}{{ reasonText(m.reason) }}
                            <span class="pt__spacer" />
                            <a-button v-if="canWrite" size="small" type="primary" @click="applyReco(`model:${m.blockId}`)">
                              {{ t('pipelineManage.pt.apply.reco') }}
                            </a-button>
                          </div>
                          <table class="pt__tbl pt__tbl--sub">
                            <thead>
                              <tr>
                                <th>{{ t('pipelineManage.pt.col.field') }}</th>
                                <th>{{ t('pipelineManage.pt.col.type') }}</th>
                                <th>{{ t('pipelineManage.pt.col.cur') }}</th>
                                <th>{{ t('pipelineManage.pt.col.reco') }}</th>
                                <th>{{ t('pipelineManage.pt.col.def') }}</th>
                                <th>{{ t('pipelineManage.pt.col.status') }}</th>
                              </tr>
                            </thead>
                            <tbody>
                              <tr
                                v-for="f in m.fields"
                                :key="f.rk"
                                :class="{ 'pt__diff': fieldDiff(effectiveValue(m.params, f.rk, f.default), m.recommended, f.rk) }"
                              >
                                <td class="mono"><b>{{ f.rk }}</b><div v-if="f.help" class="pt__help">{{ f.help }}</div></td>
                                <td class="mono">{{ f.type }}</td>
                                <td>
                                  <span v-if="isEnvValue(m.params[f.rk])" class="mono small">{{ displayVal(m.params[f.rk]) }}</span>
                                  <a-select
                                    v-else-if="f.choices"
                                    :value="m.params[f.rk] == null ? undefined : String(m.params[f.rk])"
                                    :options="f.choices.map((x) => ({ value: x, label: x }))"
                                    :disabled="!canWrite"
                                    size="small"
                                    class="pt__in"
                                    @change="(v: unknown) => commitModelParam(m, f.rk, String(v), f.type)"
                                  />
                                  <a-select
                                    v-else-if="f.type === 'bool'"
                                    :value="m.params[f.rk] ? 'true' : 'false'"
                                    :options="[{ value: 'true', label: 'true' }, { value: 'false', label: 'false' }]"
                                    :disabled="!canWrite"
                                    size="small"
                                    class="pt__in"
                                    @change="(v: unknown) => commitModelParam(m, f.rk, String(v), 'bool')"
                                  />
                                  <a-input
                                    v-else
                                    :value="paramInputValue(m.params[f.rk])"
                                    :disabled="!canWrite"
                                    size="small"
                                    class="pt__in mono"
                                    @blur="inputCommit((raw) => commitModelParam(m, f.rk, raw, f.type))"
                                    @press-enter="inputCommit((raw) => commitModelParam(m, f.rk, raw, f.type))"
                                  />
                                </td>
                                <td class="mono">{{ displayVal(m.recommended[f.rk]) }}</td>
                                <td class="mono">{{ displayVal(f.default) }}</td>
                                <td>
                                  <a-tag v-if="fieldDiff(effectiveValue(m.params, f.rk, f.default), m.recommended, f.rk)" color="warning">
                                    {{ t('pipelineManage.pt.reco.diff', { n: 1 }) }}
                                  </a-tag>
                                  <a-tag v-else color="success">{{ t('pipelineManage.pt.reco.equal') }}</a-tag>
                                </td>
                              </tr>
                            </tbody>
                          </table>
                        </td>
                      </tr>
                    </template>
                  </tbody>
                </table>
              </div>
              <div class="pt__schemabar muted small">{{ t('pipelineManage.pt.tmFields') }}</div>
            </div>

            <!-- ④ 关联服务 -->
            <div v-else-if="ws === 'services'" class="pt__pane">
              <div class="pt__pane-head">
                <h3>{{ t('pipelineManage.pt.ws.services') }}</h3>
                <span class="pt__spacer" />
                <a-button v-if="canWrite" size="small" type="primary" @click="applyReco('service:*')">{{ t('pipelineManage.pt.apply.all') }}</a-button>
              </div>
              <div class="pt__tscroll">
                <table class="pt__tbl">
                  <thead>
                    <tr>
                      <th>{{ t('pipelineManage.pt.col.target') }}</th>
                      <th>{{ t('pipelineManage.pt.col.service') }}</th>
                      <th>{{ t('pipelineManage.pt.col.machine') }}</th>
                      <th>{{ t('pipelineManage.pt.col.engine') }}</th>
                      <th>{{ t('pipelineManage.pt.col.endpoint') }}</th>
                      <th>{{ t('pipelineManage.pt.col.state') }}</th>
                      <th>{{ t('pipelineManage.pt.col.params') }}</th>
                      <th>{{ t('pipelineManage.pt.col.status') }}</th>
                      <th>{{ t('common.actions') }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <template v-for="s in bindings?.services ?? []" :key="s.target">
                      <tr class="pt__bind" :class="{ 'pt__bind--sel': openBind === `service:${s.target}` }" @click="toggleBind(`service:${s.target}`)">
                        <td class="mono"><b>{{ serviceLabel(s) }}</b></td>
                        <td class="mono">
                          <span v-if="s.serviceId">{{ s.serviceId }}</span>
                          <span v-else class="muted">{{ t('pipelineManage.pt.unbound') }}</span>
                        </td>
                        <td class="mono">{{ s.service?.machineId ?? '—' }}</td>
                        <td class="mono">{{ s.service?.engine ?? '—' }}</td>
                        <td class="mono">{{ serviceEndpoint(s) }}</td>
                        <td>
                          <a-tag v-if="s.service" :color="s.service.state === 'registered' ? 'green' : 'orange'">{{ s.service.state }}</a-tag>
                          <span v-else>—</span>
                        </td>
                        <td class="mono">{{ s.service ? Object.keys(s.params).length : '—' }}</td>
                        <td>
                          <template v-if="s.service">
                            <a-tag v-if="s.offCount" color="warning">{{ t('pipelineManage.pt.reco.diff', { n: s.offCount }) }}</a-tag>
                            <a-tag v-else color="success">{{ t('pipelineManage.pt.reco.equal') }}</a-tag>
                          </template>
                          <span v-else class="muted">{{ t('pipelineManage.pt.bind') }}</span>
                        </td>
                        <td @click.stop>
                          <a-select
                            :value="s.serviceId ?? undefined"
                            :options="s.candidates.map((c) => ({ value: c.serviceId, label: c.serviceId }))"
                            :placeholder="t('pipelineManage.pt.svc.bind')"
                            :disabled="!canWrite"
                            size="small"
                            allow-clear
                            class="pt__model-sel"
                            @change="(v: unknown) => selectService(s, v ? String(v) : null)"
                          />
                          <a-button v-if="canWrite" size="small" :disabled="!s.serviceId" @click="applyReco(`service:${s.target}`)">
                            {{ t('pipelineManage.pt.apply.reco') }}
                          </a-button>
                        </td>
                      </tr>
                      <tr v-if="openBind === `service:${s.target}` && s.service" class="pt__subrow">
                        <td colspan="9">
                          <div class="pt__reason muted small">
                            {{ t('pipelineManage.pt.reason.why') }}{{ reasonText(s.reason) }}
                            <span class="pt__spacer" />
                            <a-button v-if="canWrite" size="small" type="primary" @click="applyReco(`service:${s.target}`)">
                              {{ t('pipelineManage.pt.apply.reco') }}
                            </a-button>
                          </div>
                          <table class="pt__tbl pt__tbl--sub">
                            <thead>
                              <tr>
                                <th>{{ t('pipelineManage.pt.col.field') }}</th>
                                <th>{{ t('pipelineManage.pt.col.type') }}</th>
                                <th>{{ t('pipelineManage.pt.col.cur') }}</th>
                                <th>{{ t('pipelineManage.pt.col.reco') }}</th>
                                <th>{{ t('pipelineManage.pt.col.status') }}</th>
                              </tr>
                            </thead>
                            <tbody>
                              <tr
                                v-for="f in serviceParamFields(s)"
                                :key="f.rk"
                                :class="{ 'pt__diff': fieldDiff(s.params[f.rk], s.recommended, f.rk) }"
                              >
                                <td class="mono"><b>{{ f.rk }}</b></td>
                                <td class="mono">{{ f.type }}</td>
                                <td>
                                  <a-select
                                    v-if="f.type === 'bool'"
                                    :value="s.params[f.rk] ? 'true' : 'false'"
                                    :options="[{ value: 'true', label: 'true' }, { value: 'false', label: 'false' }]"
                                    :disabled="!canWrite"
                                    size="small"
                                    class="pt__in"
                                    @change="(v: unknown) => commitServiceParam(s, f.rk, String(v), 'bool')"
                                  />
                                  <a-input
                                    v-else
                                    :value="paramInputValue(s.params[f.rk])"
                                    :disabled="!canWrite"
                                    size="small"
                                    class="pt__in mono"
                                    @blur="inputCommit((raw) => commitServiceParam(s, f.rk, raw, f.type))"
                                    @press-enter="inputCommit((raw) => commitServiceParam(s, f.rk, raw, f.type))"
                                  />
                                </td>
                                <td class="mono">{{ displayVal(s.recommended[f.rk]) }}</td>
                                <td>
                                  <a-tag v-if="fieldDiff(s.params[f.rk], s.recommended, f.rk)" color="warning">
                                    {{ t('pipelineManage.pt.reco.diff', { n: 1 }) }}
                                  </a-tag>
                                  <a-tag v-else color="success">{{ t('pipelineManage.pt.reco.equal') }}</a-tag>
                                </td>
                              </tr>
                            </tbody>
                          </table>
                        </td>
                      </tr>
                    </template>
                  </tbody>
                </table>
              </div>
              <div class="pt__schemabar muted small">{{ t('pipelineManage.pt.tsFields') }}</div>
            </div>

            <!-- ⑤ 文档（原型无嵌套卡片：rowline + pre 直接位于工作台卡内） -->
            <div v-else>
              <div class="pt__pane-head">
                <a-button size="small" @click="copyJson">{{ t('pipelineManage.pt.copy') }}</a-button>
                <template v-if="diagSummary">
                  <a-tag :color="diagSummary.ok ? 'green' : 'red'">
                    {{ diagSummary.ok ? t('pipelineManage.pt.diag.ok') : t('pipelineManage.pt.diag.bad', { n: diagSummary.errors, m: diagSummary.warnings }) }}
                  </a-tag>
                  <a-tag>{{ t(`pipelineManage.validate.mode.${diagSummary.mode}`) }}</a-tag>
                </template>
              </div>
              <ul v-if="diag?.diagnostics.length" class="pt__diag">
                <li v-for="(d, i) in diag.diagnostics" :key="i" :class="d.level === 'error' ? 'pt__diag-err' : 'pt__diag-warn'">
                  {{ d.message }}
                </li>
              </ul>
              <pre class="pt__pre mono">{{ JSON.stringify(doc, null, 2) }}</pre>
            </div>
          </div>
        </a-spin>
      </div>
    </div>

    <!-- 文档 JSON 编辑 -->
    <a-modal v-model:open="jsonOpen" :title="t('pipelineManage.form.editTitle', { name })" width="720px" @ok="saveJson">
      <a-textarea v-model:value="jsonText" :rows="16" class="mono" />
      <a-alert v-if="jsonError" type="error" :message="jsonError" show-icon class="pt__modal-alert" />
      <template #footer>
        <a-button @click="jsonOpen = false">{{ t('common.cancel') }}</a-button>
        <a-button type="primary" @click="saveJson">{{ t('common.save') }}</a-button>
      </template>
    </a-modal>

    <!-- 新增模板 -->
    <a-modal v-model:open="createOpen" :title="t('pipelineManage.pt.newTitle')" @ok="submitCreate">
      <a-input v-model:value="createForm.name" :placeholder="t('pipelineManage.form.name')" class="pt__modal-field" />
      <a-input v-model:value="createForm.description" :placeholder="t('pipelineManage.form.desc')" class="pt__modal-field" />
      <a-select v-model:value="createForm.scene" :options="sceneOptions" :placeholder="t('pipelineManage.pt.scene')" class="pt__modal-field" />
      <a-select v-model:value="createForm.from" :options="createFromOptions" :placeholder="t('pipelineManage.pt.newFrom')" class="pt__modal-field" />
      <a-alert v-if="createError" type="error" :message="createError" show-icon class="pt__modal-alert" />
      <template #footer>
        <a-button @click="createOpen = false">{{ t('common.cancel') }}</a-button>
        <a-button type="primary" :loading="creating" @click="submitCreate">{{ t('common.save') }}</a-button>
      </template>
    </a-modal>

    <!-- 添加挂接节点 -->
    <a-modal v-model:open="addNodeOpen" :title="t('pipelineManage.pt.nodeAddTitle', { a: addNodeRole })" :footer="null" width="640px">
      <div class="pt__add-grid">
        <div v-for="n in addableTypes" :key="n.type" class="pt__add-item">
          <b class="mono">{{ n.type }}</b> <a-tag color="blue">{{ n.impl ?? '—' }}</a-tag>
          <div class="muted small">{{ n.anchors.map((a) => a.join(' · ')).join(', ') }}</div>
          <a-button size="small" class="pt__modal-alert" @click="addNode(n.type)">{{ t('pipelineManage.pt.node.add') }}</a-button>
        </div>
        <p v-if="!addableTypes.length" class="muted small">—</p>
      </div>
    </a-modal>
  </div>
</template>

<style scoped>
/*
 * 模板工作台样式严格对齐原型 console/design/console-refactor-demo.html：
 * 面板基调取 .card / .kpi / .grid.g4（L70-115），工作台取 pt.* 区块（L456-500），
 * 画布取 pipe-* / .pnode（L427-455）。设计变量经 styles/tokens.ts 注入为
 * --s2s-*，与原型变量一一对应（surface/border/accent/radius/mono）。
 */

/* ── KPI（原型 .grid.g4 + .kpi）── */
.pt__kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; }
@media (max-width: 1100px) { .pt__kpis { grid-template-columns: repeat(2, 1fr); } }
.pt__kpi { background: var(--s2s-color-surface); border: 1px solid var(--s2s-color-border); border-radius: var(--s2s-radius-md); padding: 14px 16px; }
.pt__kpi-label { font-size: 12px; color: var(--s2s-color-muted); }
.pt__kpi-value { font-size: 24px; font-weight: 680; margin-top: 6px; font-variant-numeric: tabular-nums; }
.pt__kpi-sub { font-size: 11px; color: var(--s2s-color-faint); margin-top: 4px; }

/* ── 双栏骨架（原型 .pt-wrap：280px 左列 + 16px 间距）── */
.pt__wrap { display: grid; grid-template-columns: 280px minmax(0, 1fr); gap: 16px; align-items: start; margin-top: 16px; }
@media (max-width: 1200px) { .pt__wrap { grid-template-columns: 1fr; } }

/* 面板卡（原型 .card：surface 底 + border + radius-md + 16/18 内边距） */
.pt__ws, .pt__pane, .pt__empty, .pt__legacy { background: var(--s2s-color-surface); border: 1px solid var(--s2s-color-border); border-radius: var(--s2s-radius-md); padding: 16px 18px; }

/* ── 左列：搜索 + 场景 chips + 模板列表（原型 .rowline/.chips/.pt-list/.pt-item）── */
.pt__left-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; }
.pt__search { flex: 1; min-width: 140px; }
.pt__chips { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
.pt__chip { padding: 4px 12px; border-radius: 999px; border: 1px solid var(--s2s-color-border-strong); background: transparent; color: var(--s2s-color-muted); font: inherit; font-size: 12px; cursor: pointer; }
.pt__chip--active { background: var(--s2s-color-accent-soft); border-color: var(--s2s-color-accent); color: var(--s2s-color-accent); }
.pt__list { display: flex; flex-direction: column; gap: 8px; }
.pt__item { padding: 10px 12px; border: 1px solid var(--s2s-color-border); border-radius: var(--s2s-radius-md); background: var(--s2s-color-surface); cursor: pointer; }
.pt__item:hover { border-color: var(--s2s-color-border-strong); }
.pt__item--sel { border-color: var(--s2s-color-accent); background: var(--s2s-color-accent-soft); }
.pt__item-name { font-weight: 600; }
.pt__item-desc { font-size: 12px; color: var(--s2s-color-muted); margin-top: 3px; line-height: 1.45; }
.pt__item-tags { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 7px; align-items: center; }

/* 提示条（原型 .note：warning 色细边框卡） */
.pt__note, .pt__hint { font-size: 12px; color: var(--s2s-color-warning); background: rgba(232, 179, 57, 0.08); border: 1px solid rgba(232, 179, 57, 0.35); border-radius: var(--s2s-radius-sm); padding: 8px 12px; margin: 0 0 14px; }
.pt__hint { margin: 0 0 12px; }

/* ── 右列头部（原型 .pt-head + .fin：名称自适应撑满，描述整行）── */
.pt__right { min-width: 0; }
.pt__head { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-bottom: 12px; }
.pt__name { width: auto; flex: 1; min-width: 180px; font-weight: 600; }
.pt__scene { width: 150px; }
.pt__spacer { flex: 1; }
.pt__desc { flex-basis: 100%; }

/* 分区 tabs（原型 .pt-sub + .tabbtn + .cnt） */
.pt__tabs { display: flex; gap: 2px; border-bottom: 1px solid var(--s2s-color-border); margin-bottom: 12px; flex-wrap: wrap; }
.pt__tab { background: none; border: none; border-bottom: 2px solid transparent; color: var(--s2s-color-muted); padding: 7px 12px; font-size: 12.5px; cursor: pointer; }
.pt__tab--active { color: var(--s2s-color-text); border-bottom-color: var(--s2s-color-primary); font-weight: 600; }
.pt__tab-cnt { display: inline-block; margin-left: 6px; padding: 0 6px; border-radius: 999px; background: var(--s2s-color-surface-3); font-size: 11px; color: var(--s2s-color-muted); }
.pt__tab--active .pt__tab-cnt { background: var(--s2s-color-accent-soft); color: var(--s2s-color-accent); }

/* fin 输入件观感（原型 .fin：surface-2 底 + border-strong 边 + 6px 圆角） */
.pt :deep(.ant-input),
.pt :deep(.ant-input-affix-wrapper),
.pt :deep(.ant-select-single:not(.ant-select-customize-input) .ant-select-selector) {
  background: var(--s2s-color-surface-2);
  border-color: var(--s2s-color-border-strong);
  border-radius: 6px;
  color: var(--s2s-color-text);
}
.pt :deep(.ant-input:disabled),
.pt :deep(.ant-select-disabled .ant-select-selector) { opacity: 0.55; cursor: not-allowed; }
/* fin 字号（原型 .fin：13px、内边距 7px 10px；small 尺寸保持 AntDV 默认） */
.pt :deep(.ant-input:not(.ant-input-sm)) { padding: 7px 10px; font-size: 13px; }
.pt :deep(.ant-select:not(.ant-select-sm)) { font-size: 13px; }
/* 表格内输入件（原型 .pt-in：12.5px mono、内边距 5px 8px） */
.pt :deep(.pt__tbl .ant-input), .pt :deep(.pt__tbl .ant-select-selector) { font-size: 12.5px; }
.pt :deep(.pt__tbl .ant-input) { padding: 5px 8px; }

/* 原型 .tag 徽标规格（11px 胶囊 + 各色映射）覆盖 AntDV 标签预设色 */
.pt :deep(.ant-tag) { font-size: 11px; padding: 2px 8px; border-radius: 999px; line-height: 1.6; border: 1px solid var(--s2s-color-border-strong); background: var(--s2s-color-surface-2); color: var(--s2s-color-muted); }
.pt :deep(.ant-tag-warning), .pt :deep(.ant-tag-gold) { color: var(--s2s-color-warning); background: rgba(232, 179, 57, 0.1); border-color: rgba(232, 179, 57, 0.4); }
.pt :deep(.ant-tag-success), .pt :deep(.ant-tag-green) { color: var(--s2s-color-success); background: rgba(53, 196, 138, 0.1); border-color: rgba(53, 196, 138, 0.4); }
.pt :deep(.ant-tag-blue), .pt :deep(.ant-tag-geekblue), .pt :deep(.ant-tag-processing) { color: var(--s2s-color-accent); background: var(--s2s-color-accent-soft); border-color: rgba(91, 140, 255, 0.4); }
.pt :deep(.ant-tag-orange) { color: var(--s2s-color-orange); background: rgba(240, 160, 92, 0.1); border-color: rgba(240, 160, 92, 0.4); }

/* ── ① 管线编排（原型 .pt-grid2 / .card.pipe-canvas.pt-canvas / .pipe-* / .pnode）── */
.pt__grid2 { display: grid; grid-template-columns: minmax(0, 1fr) 330px; gap: 14px; align-items: start; }
@media (max-width: 1300px) { .pt__grid2 { grid-template-columns: 1fr; } }
.pt__canvas { background: var(--s2s-color-surface); border: 1px solid var(--s2s-color-border); border-radius: var(--s2s-radius-md); padding: 14px; overflow-x: auto; }
.pt__cols { display: flex; align-items: center; min-width: 0; }
.pt__col { display: flex; flex-direction: column; align-items: center; gap: 10px; min-width: 128px; position: relative; }
.pt__slot { min-height: 70px; width: 100%; display: flex; flex-direction: column; gap: 8px; align-items: center; justify-content: flex-end; }
.pt__slot--below { justify-content: flex-start; }
.pt__node { position: relative; width: 120px; border: 1px solid var(--s2s-color-border-strong); border-radius: 10px; padding: 9px 10px; background: var(--s2s-color-surface-2); color: var(--s2s-color-text); cursor: pointer; text-align: center; }
.pt__node--trunk { border-width: 2px; }
.pt__node--sel { border-color: var(--s2s-color-primary); box-shadow: 0 0 0 2px var(--s2s-color-accent-soft); }
.pt__node--off { opacity: 0.55; }
.pt__node-name { font-weight: 600; font-size: 13px; }
.pt__node-sub { font-size: 11px; color: var(--s2s-color-muted); margin-top: 2px; font-family: var(--s2s-font-mono); }
/* 环节连通状态标识（启动期采集，2026-12-12）：绿=online，灰=offline */
.pt__st-dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: var(--s2s-color-muted); margin-right: 5px; }
.pt__st { display: inline-flex; align-items: center; margin-left: 6px; font-size: 11px; line-height: 1; }
.pt__st .pt__st-dot { margin: 0 4px 0 0; }
.pt__st--on { color: var(--s2s-color-success); }
.pt__st--on .pt__st-dot { background: var(--s2s-color-success); }
.pt__st--off { color: var(--s2s-color-muted); }
.pt__add { font-size: 11px; margin-top: 4px; }
.pt__arrow { display: flex; flex-direction: column; align-items: center; justify-content: center; min-width: 44px; font-size: 11px; color: var(--s2s-color-muted); }
.pt__arrow b { font-size: 16px; color: var(--s2s-color-faint); font-weight: 400; line-height: 1; }
.pt__legend { display: flex; gap: 14px; flex-wrap: wrap; font-size: 12px; color: var(--s2s-color-muted); margin-top: 10px; }

/* 检视器（原型 .card.pt-insp） */
.pt__insp { background: var(--s2s-color-surface); border: 1px solid var(--s2s-color-border); border-radius: var(--s2s-radius-md); padding: 14px; }
.pt__insp h4 { margin: 0 0 10px; font-size: 13px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.pt__field { margin: 9px 0; }
.pt__field > label { display: block; font-size: 12.5px; color: var(--s2s-color-muted); margin-bottom: 6px; }
.pt__kv { display: flex; gap: 6px; align-items: center; margin-bottom: 6px; }
.pt__kv-key { flex: 0 0 110px; overflow: hidden; text-overflow: ellipsis; }

/* ── ②③④ 参数面板（原型 .card + .rowline + .tscroll + table.tbl + pt-* 行态）── */
.pt__pane-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 10px; }
.pt__pane-head h3 { margin: 0; font-size: 14px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.pt__tscroll { overflow-x: auto; }
.pt__tbl { width: 100%; border-collapse: collapse; font-size: 13px; }
.pt__tbl th { text-align: left; color: var(--s2s-color-faint); font-weight: 500; font-size: 12px; padding: 8px 10px; border-bottom: 1px solid var(--s2s-color-border-strong); white-space: nowrap; }
.pt__tbl td { padding: 9px 10px; border-bottom: 1px solid var(--s2s-color-border); vertical-align: middle; }
.pt__tbl tr:last-child td { border-bottom: 0; }
.pt__tbl--sub { margin-top: 10px; }
.pt__ghead td { background: var(--s2s-color-surface-3); color: var(--s2s-color-text); font-size: 11px; letter-spacing: 0.06em; padding: 7px 10px; }
tr.pt__diff td { background: rgba(232, 179, 57, 0.06); }
tr.pt__bind { cursor: pointer; }
tr.pt__bind:hover td { background: var(--s2s-color-surface-2); }
tr.pt__bind--sel td { background: var(--s2s-color-accent-soft); }
tr.pt__subrow td { background: var(--s2s-color-surface-2); padding: 10px 14px 12px; }
.pt__help { font-size: 11px; color: var(--s2s-color-faint); margin-top: 2px; max-width: 360px; line-height: 1.4; }
.pt__in { width: 100%; min-width: 120px; max-width: 220px; font-family: var(--s2s-font-mono); font-size: 12.5px; }
.pt__model-sel { min-width: 180px; max-width: 260px; margin-right: 6px; }
.pt__reason { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 12px; color: var(--s2s-color-muted); margin-bottom: 8px; }
.pt__schemabar { font-size: 11.5px; color: var(--s2s-color-faint); margin-top: 10px; line-height: 1.6; }

/* 显存条（原型 .pt-vram + .bar：accent→purple 渐变） */
.pt__vram { display: flex; align-items: center; gap: 10px; font-size: 12.5px; flex: 1; min-width: 240px; max-width: 380px; }
.pt__vram-bar { flex: 1; min-width: 100px; height: 6px; border-radius: 3px; background: var(--s2s-color-surface-3); overflow: hidden; }
.pt__vram-bar i { display: block; height: 100%; background: linear-gradient(90deg, var(--s2s-color-accent), var(--s2s-color-purple)); }

/* ── ⑤ 文档（原型 .pt-pre：surface-2 底 + border + radius-sm）── */
.pt__diag { margin: 0 0 10px; padding-left: 18px; }
.pt__diag-err { color: var(--s2s-color-danger); }
.pt__diag-warn { color: var(--s2s-color-warning); }
.pt__pre { margin: 0; font-size: 12px; line-height: 1.55; max-height: 560px; overflow: auto; padding: 14px; background: var(--s2s-color-surface-2); border: 1px solid var(--s2s-color-border); border-radius: var(--s2s-radius-sm); white-space: pre; font-family: var(--s2s-font-mono); }

/* 模态框字段（原型 .field / .set-grid / .sfield） */
.pt__modal-field { display: block; margin: 12px 0; }
.pt__modal-alert { margin-top: 10px; }
.pt__add-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
.pt__add-item { border: 1px solid var(--s2s-color-border); border-radius: var(--s2s-radius-md); padding: 10px 12px; background: var(--s2s-color-surface-2); }

.mono { font-family: var(--s2s-font-mono); }
.small { font-size: 12px; }
.muted { color: var(--s2s-color-muted); }
</style>