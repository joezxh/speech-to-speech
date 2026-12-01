// 服务注册页（原型 console-refactor-demo.html#/services）。
export default {
  desc: '注册服务与集群机器、模型卡片相互关联；每条关联均通过机器 Agent 验证（console → agent 命令 → 本机 pipeline → 回执）。',
  hint: '已注册机器 ↔ 已注册服务 ↔ 已注册模型',
  note: '最近一次 agent 采集：',
  never: '从未',
  empty: '还没有服务。',
  kpi: {
    services: '已注册服务',
    nodes: '机器数',
    linked: '机器-模型关联',
    deployed: '部署机器数',
    online: 'Agent 在线',
    verified: '已验证关联',
    unverified: '未验证'
  },
  col: {
    id: '服务 ID', kind: '类型', machine: '机器', agent: 'Agent',
    modelId: '模型 ID', params: '启动参数', status: '状态',
    regInfo: '注册信息', verify: '验证状态', actions: '操作'
  },
  kind: {
    all: '全部', pipeline: '会话 Pipeline', llm: 'LLM 推理',
    embed: 'Embedding / RAG', jepa: 'JEPA 世界模型', video: '视频生成',
    speech: '语音类型', decision: '决策类型', vision: '视觉理解',
    music: '音乐生成', digital_human: '数字人', image_gen: '图片生成',
    stt: '语音识别', tts: '语音合成', vad: '语音活动检测', ser: '语音情感识别',
    voiceprint: '声纹嵌入', endpoint: '接口服务'
  },
  pager: {
    range: '{from}-{to} / {total}',
    size: '每页',
    prev: '上一页',
    next: '下一页'
  },
  agent: {
    online: '在线', degraded: '降级', draining: '排空', offline: '离线', unregistered: '未注册',
    verified: '已验证', failed: '验证失败', unverified: '未验证'
  },
  status: {
    registered: '已注册', draining: '排空中', ok: '正常', warn: '降级', bad: '异常'
  },
  verify: 'Agent 验证',
  verifyAll: '全部验证',
  collect: '从 Agent 采集',
  add: '新增服务',
  edit: '编辑',
  save: '保存',
  cancel: '取消',
  close: '关闭',
  form: {
    titleCreate: '新增服务',
    titleEdit: '编辑服务',
    serviceId: '服务 ID',
    serviceIdHint: '仅限字母、数字与中划线（字母/数字开头）。',
    machine: '机器',
    kind: '负载类型',
    enabled: '启用',
    engine: '引擎',
    model: '模型',
    port: '端口',
    vram: '显存（G）',
    svcTitle: '声明负载 / 服务',
    svcHint: 'pipeline 为必选项 —— 它是负载均衡的调度对象。其余负载按实际推理服务填写。',
    locked: 'pipeline 为必选项 —— 它是负载均衡的调度对象',
    testTitle: 'Agent 验证',
    testHint: '保存前必须通过机器 Agent 验证；验证失败不会写入服务。'
  },
  validation: {
    badPort: '{kind} 端口非法 —— 应为 2–5 位数字。',
    badModel: '{kind} 必须填写模型名。',
    dupPort: '该主机上端口 {port} 重复（{kind}）。',
    required: '必填',
    badId: '仅限字母、数字与中划线（字母/数字开头）。',
    dupId: '已存在',
    saveFailed: '保存失败 —— 服务尚未落库，请修正后重试。'
  },
  test: {
    step1: '注册中心连通性 —— {machine}',
    step2: '已下发验证指令 —— 等待机器端 Agent',
    step3: 'Agent 握手 · 本机 pipeline 健康检查',
    running: '测试中…',
    ok: '通过',
    fail: '失败',
    back: '返回修改',
    run: '重新验证',
    pass: '验证通过 —— {id} 已通过 Agent 校验。',
    failed: '在等待窗口内未检测到 {machine} 对 {id} 的有效回执 —— 服务未保存。'
  },
  toast: {
    ok: 'Agent {machine} 已验证 {id} —— 本机 pipeline 可达',
    fail: 'Agent {machine} 对 {id} 不可达 —— 验证失败',
    all: '全部服务关联已通过 Agent 验证',
    allResult: 'Agent 验证通过 {ok}/{total} 条服务关联',
    collected: '经 Agent 采集了 {n} 条机器-模型关联的启动参数',
    collectedResult: '经 Agent 采集：{ok}/{total} 台机器成功，共 {count} 条关联',
    saved: '服务已保存',
    created: '服务已创建',
    collectFailed: '采集失败'
  }
}
