export default {
  page: { desc: '当前账号的语音模型、角色提示词与通话参数。' },
  reset: { label: '重置', body: '所有参数将恢复为默认值。' },
  err: { prompt: 'role 提示词需控制在 2000 字以内。' },
  save: '保存设置',
  toast: {
    saved: '设置已保存',
    reset: '设置已恢复默认值',
    pushFailed: '设置已保存，但下发失败：{message}',
    overridden: '{names} 已被同组的优先字段覆盖'
  }
}