export default {
  title: '管线编辑器',
  tabs: { topology: '拓扑', timeline: '时序' },
  timelinePlaceholder: '实时观测与泳道时序将在 M5 上线',
  actions: {
    validate: '校验',
    publish: '发布',
    discard: '丢弃草稿',
    upgrade: '升级到 v2',
    addNode: '+ 添加节点',
    validatedOk: '校验通过',
    publishedOk: '发布成功',
    canvasDraftDiscarded: '已丢弃画布草稿',
    patchDiscarded: '已丢弃补丁'
  },
  status: {
    dirty: '有未保存改动',
    saved: '已保存',
    offline: '实例离线',
    saving: '保存中…',
    loading: '加载中…'
  },
  inspector: {
    empty: '选择一个节点以编辑参数',
    global: '全局',
    edge: '边（只读）',
    backend: 'backend',
    backendPlaceholder: '选择 backend',
    enabled: 'enabled',
    settings: 'settings',
    addField: '添加',
    removeNode: '删除节点',
    placeholder: '未实装',
    key: 'key',
    value: 'value',
    keyEmpty: '请输入 key',
    keyExists: 'key 已存在'
  },
  node: {
    trunk: 'trunk',
    disabled: '已停用'
  },
  diagnostics: {
    title: '校验诊断',
    mode: '校验模式',
    empty: '暂无诊断',
    structuralWarn: '结构校验：目标实例不可达',
    runtimeWarn: 'runtime：console 包版本，可能与目标引擎偏斜'
  },
  publish: {
    title: '发布检查清单',
    requiresRestart: '需重启',
    hotApplicable: '可热更',
    confirm: '确认发布',
    cancel: '取消',
    noStructuralChange: '无结构变更',
    nodeChanges: '节点变更 ({{count}})',
    paramChanges: '参数变更 ({{count}})',
    noChange: '无变更'
  },
  merge: {
    title: '存在未发布的参数补丁',
    desc: '进入画布前需处理参数草稿（param_draft），避免双草稿并存。',
    merge: '合并进画布草稿',
    discard: '丢弃补丁',
    reason: { no_param_draft: '没有参数草稿' }
  },
  conflict: {
    reload: '草稿已被他人修改，请刷新后重试'
  },
  error: {
    loadDraft: '加载管线草稿失败',
    validate: '校验失败',
    diff: 'diff 失败',
    publish: '发布失败',
    merge: '合并失败',
    discard: '丢弃失败'
  }
}
