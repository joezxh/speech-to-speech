export default {
  title: '管线编辑器',
  tabs: { topology: '拓扑', timeline: '时序' },
  timelinePlaceholder: '实时观测与泳道时序将在 M5 上线',
  actions: { validate: '校验', publish: '发布', discard: '丢弃草稿', upgrade: '升级到 v2' },
  status: { dirty: '有未保存改动', saved: '已保存', offline: '实例离线' },
  inspector: {
    empty: '选择一个节点以编辑参数',
    global: '全局',
    edge: '边（只读）'
  },
  diagnostics: { title: '校验诊断', mode: '校验模式', empty: '暂无诊断' },
  publish: {
    title: '发布检查清单',
    requiresRestart: '需重启',
    hotApplicable: '可热更',
    confirm: '确认发布',
    cancel: '取消'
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
  }
}
