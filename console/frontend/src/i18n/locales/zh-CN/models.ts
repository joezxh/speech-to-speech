export default {
  desc: '从 pipeline 注册的模型卡片与 handler 参数 schema（首启种子数据，同步刷新）。作为参数模板校验、机器部署校验、热更字段声明的单一事实源。',
  kpi: {
    cards: '已注册模型',
    available: '可用',
    backends: 'Handler 后端',
    schemas: '参数 schema',
    planned: '规划中'
  },
  sync: '全量同步',
  synced: '最近同步',
  never: '未同步（种子数据）',
  syncHint: 'agent 上报 → console 合并',
  seed: '种子数据 · 与 /internal/model-cards 同源导出',
  note: 'managed_status 为控制台侧管理字段：同步只刷新快照、不覆盖管理字段。未注册的 workload 模型仅告警不阻断。',
  empty: '没有符合条件的模型。',
  pager: {
    range: '第 {from}–{to} 条 / 共 {total} 条',
    size: '每页',
    prev: '上一页',
    next: '下一页'
  },
  col: {
    id: '模型 ID',
    name: '名称',
    kind: '类型',
    backend: '后端',
    weight: '权重格式',
    vram: '最低显存',
    license: '许可证',
    status: '上报状态',
    managed: '控制台启用',
    repo: '仓库 ID',
    provider: '提供方',
    notes: '备注',
    deployed: '部署机器',
    deployment: '部署形态',
    modelNames: '可用模型名',
    modelFileNames: '权重文件名'
  },
  kind: {
    stt: '语音识别',
    llm: '文本大模型',
    tts: '语音合成',
    vad: '语音检测',
    vision: '视觉模型',
    omni: '全模态模型',
    image: '图片生成模型',
    video: '视频生成模型',
    embedding: '向量模型',
    decision: '决策模型',
    other: '其它'
  },
  deployment: {
    cloud: '云端',
    local: '本地'
  },
  status: {
    available: '可用',
    planned: '规划中',
    deprecated: '已弃用'
  },
  managed: {
    on: '已启用',
    off: '已停用',
    enable: '启用',
    disable: '停用'
  },
  detail: {
    title: '模型卡片 · {id}',
    load: '默认加载参数',
    none: '无',
    schema: 'Handler 参数 schema · {backend}',
    caps: '能力',
    tags: '服务标签',
    vram: '后端显存',
    readonly: '校验以该 schema 快照优先，旧参数目录兜底。',
    deployments: '机器关联（Agent 采集）· {n}',
    nodeploy: '当前没有机器运行该模型。'
  },
  schema: {
    type: '类型',
    def: '默认值',
    choices: '可选值',
    help: '说明'
  },
  agent: {
    online: '在线',
    degraded: '降级',
    draining: '排空',
    offline: '离线',
    unregistered: '未注册',
    verified: '已验证',
    failed: '验证失败',
    unverified: '未验证',
    verify: 'Agent 验证',
    collect: '从 Agent 采集',
    collected: '经 Agent 采集了 {n} 条机器-模型关联的启动参数'
  },
  edit: {
    open: '编辑',
    title: '编辑模型元数据 · {id}',
    save: '保存元数据',
    saving: '保存中…',
    backend: '后端名',
    hint: '候选项可下拉选择，也可直接录入自定义值。',
    locked: '由 pipeline / Agent 上报，控制台不可修改。',
    primaryKind: '主类型',
    kindsHint: '一个模型可支持多个类别；保存时会自动包含主类型。',
    modelNamesHint: '云端 API 可用模型名，用分号分隔，例如 gpt-4o-transcribe;whisper-1',
    modelFileNamesHint: '本地权重目录或文件名，分号分隔；用于机器页对应注册模型名',
    defaultVoices: '默认音色',
    defaultVoicesPlaceholder: '例如 Aiden, Cherry, Ethan（逗号或换行分隔）',
    defaultVoicesHint: '保存后写入音色库（来源=内置），已在参数页下拉中可直接选用；同名音色只补关联模型，不覆盖已有设置。',
    defaultVoiceLanguage: '默认音色语言',
    saved: '{id} 元数据已保存',
    failed: '保存失败：{message}'
  },
  collect: {
    title: '从 Agent 采集模型',
    desc: '选择当前集群机器下发采集命令；采集结果按模型 ID 幂等覆盖注册信息，控制台可再次编辑。',
    cluster: '当前集群',
    none: '当前集群暂无机器。',
    all: '全选',
    clear: '清空',
    count: '已选 {n} 台',
    start: '开始采集',
    busy: '采集中…',
    result: '采集完成 · 成功 {ok} 台 / 降级 {bad} 台 · 新增 {added} / 变更 {changed}',
    degraded: '降级机器：{ids}',
    failed: '采集失败：{message}'
  },
  syncResult: {
    open: '同步结果',
    title: { all: '全量同步结果', agents: 'Agent 同步结果' },
    status: { ok: '成功', partial: '部分成功', failed: '失败', empty: '暂无结果' },
    statusHint: {
      ok: '本次同步全部机器成功，数据已更新。',
      partial: '部分机器降级或存在冲突，请核对下方明细。',
      failed: '所有机器均未成功回执，本次未采集到数据。',
      empty: '尚未执行同步，或本次没有可展示的数据。'
    },
    total: '模型总量',
    changed: '变更记录',
    machines: '成功 / 机器数',
    added: '新增',
    updated: '变更',
    removed: '移除',
    machineTitle: '机器执行明细',
    detailTitle: '数据变更明细',
    col: {
      machine: '机器',
      state: '状态',
      cards: '卡片数',
      backends: '后端数',
      time: '时间',
      error: '错误',
      action: '动作',
      modelId: '模型 ID',
      name: '名称',
      version: '版本',
      source: '来源',
      modelTime: '同步时间'
    },
    action: { added: '新增', changed: '变更', removed: '移除', drift: '冲突' },
    machine: { ok: '成功', degraded: '降级' },
    emptyMachine: '没有机器参与本次同步。',
    emptyDetail: '本次同步没有新增、变更或移除的模型。',
    error: '同步失败：{message}'
  },
  toast: {
    synced: '同步完成 · 新增 {a} / 变更 {b} / 移除 {c}',
    enabled: '{id} 已启用（可参与部署校验）',
    disabled: '{id} 已停用（部署将被拒绝）'
  },
  create: {
    model: '添加模型',
    title: '手动注册模型卡片',
    modelIdPlaceholder: '例如 qwen2.5-7b',
    providerPlaceholder: '请选择供应商',
    backendPlaceholder: '请选择后端（可选）',
    kindPlaceholder: '请选择模型类型',
    vramPlaceholder: '例如 16',
    prefilled: '已根据当前筛选预选供应商「{name}」',
    hint: '控制台手动注册的卡片以 source=console_manual 保存。Agent 后续上报同 model_id 时仍会被覆盖为 agent 来源；手动元数据字段会被保留。',
    created: '模型「{id}」已创建',
    failed: '创建失败：{message}'
  },
  provider: {
    label: '供应商',
    create: '新增供应商',
    edit: '编辑供应商',
    delete: '删除供应商',
    needSelect: '请先选中一个供应商',
    cannotEditSelf: 'self 供应商不可编辑',
    cannotDeleteSelf: 'self 供应商不可删除',
    created: '供应商已创建',
    updated: '供应商已更新',
    deleted: '供应商已删除',
    saveFailed: '保存失败：{message}',
    deleteTitle: '删除 {name}',
    deleteBody: '确定要删除供应商「{name}」吗？该供应商下关联了 {count} 个模型，删除后这些模型将无法正常部署。',
    deleteFailed: '删除失败：{message}',
    fields: {
      providerId: '供应商 ID',
      providerIdPlaceholder: '如 openai / bailian / custom',
      name: '显示名称',
      namePlaceholder: '如 阿里百炼',
      type: '类型',
      apikey: 'API Key',
      apikeyHint: '留空则保持原值不变',
      apikeyPlaceholder: '输入 API Key',
      baseurl: 'Base URL',
      baseurlPlaceholder: 'https://api.example.com/v1',
      timeoutSec: '超时（秒）',
      notes: '备注'
    }
  },
  err: {
    load: '模型列表加载失败：{message}',
    sync: '同步失败：{message}',
    verify: 'Agent 验证失败：{message}',
    required: '请填写该项',
    vram: '最低显存需为不小于 0 的数字'
  },
  tabs: { providers: '供应商', backends: '后端', cards: '模型卡片' },
  backend: {
    create: '新建后端', edit: '编辑后端', detail: '后端详情',
    readonly: '由种子/Agent 同步维护：仅展示名、描述、状态、文档链接与备注可编辑',
    userOwned: '手动登记：全字段可编辑，Agent 同步会跳过本行',
    referenced: '无法删除：被 {count} 张模型卡片引用',
    created: '后端已创建', updated: '后端已更新', deleted: '后端已删除',
    badJson: '{field} 不是合法的 JSON',
    fields: {
      backendKey: '后端 Key', kind: '类型', displayName: '展示名', status: '状态',
      configPrefix: '参数前缀', vramMb: '显存估算 (MiB)', description: '描述',
      capabilities: 'capabilities（JSON）', paramSchema: 'param_schema（JSON）', docUrl: '文档链接',
      notes: '备注（同步不覆盖）', source: '来源', params: '参数数', syncedAt: '同步时间',
      display: '展示名'
    }
  },
  card: {
    create: '新建卡片', created: '卡片已创建',
    readonlyBackend: '后端由 pipeline/Agent 上报，编辑时只读',
    fields: { version: '版本', deployment: '部署形态', vram: '最低显存 (GB)', repoId: 'Repo ID / 路径' },
    err: { id: '卡片 ID 不能为空', kind: '请选择主类型' }
  }
}