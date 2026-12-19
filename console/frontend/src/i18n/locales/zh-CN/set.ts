export default {
  page: { desc: '当前账号的语音模型、角色提示词与通话参数。' },
  retired: '前台设置已下线，基础参数请到配置模块维护。',
  reset: { label: '重置', body: '所有参数将恢复为默认值。' },
  err: { prompt: 'role 提示词需控制在 2000 字以内。' },
  save: '保存设置',
  toast: {
    saved: '设置已保存',
    reset: '设置已恢复默认值',
    pushFailed: '设置已保存，但下发失败：{message}',
    overridden: '{names} 已被同组的优先字段覆盖',
    notApplied: '{names} 已保存，但不支持热更，需随发布重启后生效'
  },
  notApplied: {
    hint: '不支持热更：{names}。这些值会落库，但需随发布重启后生效。'
  }
}