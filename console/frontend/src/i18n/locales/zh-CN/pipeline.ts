export default {
  // 命名分层（设计 2026-12-01 §5.1）："管线管理"是模块入口（nav.pipelines），
  // "管线编辑"是编辑页标题；en 侧保留 "Pipeline Editor" 为白名单。
  title: '管线编辑',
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
  },
  swimlane: {
    title: '泳道时序',
    frames: '帧',
    connected: '已连接',
    disconnected: '已断开',
    waiting: '等待引擎推送帧…',
    noFrames: '无回放帧',
    missing: '丢帧 {{n}} 条（引擎与 console 之间出现时序空隙）',
    reopen: '再次开启（speculative reopen）',
    notSampled: '未采集',
    totalLanes: '{{n}} 条泳道',
    totalFrames: '{{n}} 帧',
    reopens: '{{n}} 次再次开启',
    mode: { realtime: '实时', replay: '回放' },
    replay: {
      instancePlaceholder: '实例 ID',
      turnPlaceholder: 'turn_id（可选）',
      load: '加载归档',
      total: '已加载 {{n}} 帧'
    },
    phase: {
      listening: '监听中',
      softEnded: '软结束',
      answering: '应答中',
      closed: '已关闭',
      failed: '失败'
    },
    kind: {
      speechStarted: '语音起始',
      speechStopped: '语音结束',
      partialTranscription: '部分转写',
      sttFinal: 'STT 终稿',
      sttFailed: 'STT 失败',
      audioInputCompleted: '音频输入完成',
      responseDone: '响应完成',
      toolCallReady: '工具调用就绪',
      responseFailed: '响应失败',
      bargeIn: '打断',
      cancel: '取消',
      llmFirstToken: 'LLM 首 token',
      ttsFirstAudio: 'TTS 首音',
      vadDecision: 'VAD 判定',
      dropStale: '丢弃过期',
      nodeError: '节点错误'
    },
    aria: {
      region: '管线泳道时序区域',
      connected: 'SSE 流已连接',
      disconnected: 'SSE 流已断开',
      missing: '检测到 {{n}} 帧丢失',
      lanes: '泳道列表',
      lane: '泳道 turn {{id}} rev {{rev}}',
      frame: '{{kind}} · seq {{seq}} · node {{node}}',
      barge: '打断标记'
    },
    drift: {
      healthy: '运行实例与草稿版本一致',
      restarted: '引擎重启（boot_id 变更），请确认草稿是否匹配',
      offline: '引擎离线，无法比对版本',
      healthyShort: '版本一致',
      restartedShort: '已重启',
      offlineShort: '离线'
    }
  }
}
