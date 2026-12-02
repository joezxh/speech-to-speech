// 管线管理（设计 2026-12-01 §5.2/§5.3）。与 en-US/pipelineManage.ts 键集必须一致（i18n.spec 校验）。
export default {
  title: '管线管理',
  desc: '模板与按 profile 的管线同表管理。模板是配置来源，机器直接关联的管线是线上投影；发布记录来源模板，保证线上配置永远可溯源。',
  tabs: { pipelines: '管线', templates: '模板' },
  tabHint: {
    pipelines: '每 profile 一行——机器经回落链（机器 → 集群基线 → prod）解析到这些行。机器直接关联的管线都不是模板。',
    templates: '可命名的管线文档。任何管线行都可"另存为模板"；模板经"用作草稿"落到 profile 草稿后再发布。'
  },
  col: {
    pipeline: '管线',
    profile: 'Profile',
    published: '当前发布',
    schema: 'Schema',
    nodes: '节点数',
    rev: '草稿版本',
    template: '来源模板',
    machines: '关联机器',
    updatedAt: '更新时间',
    desc: '描述',
    usage: '引用状态',
    lastPublished: '最近发布'
  },
  published: { none: '从未发布' },
  source: { direct: '直接编辑发布' },
  usage: { unreferenced: '未被引用', versions: '{v} 个版本 · {m} 台机器' },
  action: { edit: '编辑', saveAsTemplate: '另存为模板', applyDraft: '用作草稿', newTemplate: '新增模板' },
  saveAs: {
    title: '另存为模板',
    name: '模板名称',
    desc: '描述',
    cancel: '取消',
    confirm: '保存',
    ok: '已另存为模板"{name}"'
  },
  apply: {
    title: '模板用作草稿',
    profile: '目标 profile',
    confirmOverwrite: '目标 profile 已有不同的草稿，应用将覆盖它。',
    ok: '模板"{t}"已写入"{p}"草稿',
    schemaMismatch: 'Schema 不匹配：模板是 v{t}，profile 草稿是 v{p}。请先升级草稿 schema（v1 → v2）。'
  },
  del: {
    title: '删除模板',
    confirm: '确认删除模板"{name}"？删除后不可恢复。',
    inUse: '该模板仍被已发布版本引用，不能删除。',
    inUseDetail: '引用明细：{detail}',
    guide: '请改为从其它来源（直接编辑或其它模板）发布新版本；当没有任何版本再引用它时即可删除。',
    ok: '模板已删除'
  },
  form: {
    newTitle: '新增管线模板',
    editTitle: '编辑模板：{name}',
    name: '名称',
    desc: '描述',
    doc: '管线文档（JSON）',
    loadFromRow: '从管线载入…',
    validate: '校验',
    save: '保存',
    docInvalid: '文档不是合法 JSON：{msg}',
    nameRequired: '模板名称不能为空'
  },
  validate: {
    ok: '校验通过',
    failed: '{n} 个错误 · {w} 个警告',
    mode: { engine: 'engine', runtime: 'runtime', structural: 'structural' },
    structuralNote: '仅结构级校验（引擎不可达）——通过仅为参考。',
    profileUsed: '校验上下文 profile：{p}'
  },
  diagnostics: { err: { missingBackend: '块"{b}"缺少可用 backend"{k}"' }, warn: { unknownSetting: '块"{b}"存在未知参数"{k}"（引擎忽略）' } },
  empty: { pipelines: '暂无管线行', templates: '暂无模板——先把某个管线"另存为模板"。' },
  ctx: {
    template: '来源模板：{name}',
    tplRow: '正在编辑模板——保存即修改模板；须先"用作草稿"落到 profile 后才能发布。'
  },
  mach: {
    card: '机器上下文',
    profile: '生效 profile',
    snapshot: '快照对比（spec_hash）',
    lastReport: '最近上报',
    lastCommand: '最近下发'
  },
  snapshot: { match: '一致', drift: '漂移', offline: '离线', unknown: '未知' },
  dispatch: {
    btn: '下发到机器…',
    title: '下发配置到 {machine}',
    hot: '热更参数（对在途会话即时生效）',
    restart: '重启生效（需 pipeline 重启）',
    outside: '不可逐机下发的变更——请走 profile 发布',
    warning: '重启会中断该实例的在途会话。',
    ok: '下发已受理——目标 {id}'
  },
  error: { load: '加载失败：{msg}', nameConflict: '模板名称已存在', notFound: '目标不存在' }
}
