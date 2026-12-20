// 服务注册页（原型 console-refactor-demo.html#/services）。
export default {
  desc: '注册服务与集群机器、模型卡片相互关联；每条关联均通过机器 Agent 验证（console → agent 命令 → 本机 pipeline → 回执）。',
  hint: '已注册机器 ↔ 已注册服务 ↔ 已注册模型',
  note: '最近一次 agent 采集：',
  never: '从未',
  empty: '还没有服务。',
  delete: '删除',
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
  field: {
    endpoint: 'Endpoint',
    serviceKey: '服务键',
    source: '来源',
    modelName: '模型原名',
    createdAt: '创建时间',
    updatedAt: '更新时间',
    workload: '运行时负载（来自机器 Agent workload）'
  },
  source: {
    manual: '人工',
    agent: 'Agent',
    seed: '种子'
  },
  deleteConfirm: {
    title: '删除服务 {id}？',
    content: '将删除服务注册行 {id}（机器 {machine}）及其部署关联；机器命令历史会保留用于审计。此操作不可撤销。',
    confirm: '确认删除',
    cancel: '取消'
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
    serviceKey: '服务键',
    serviceKeyHint: '机器本地稳定身份键；创建时缺省等于服务 ID，保存后只读。',
    source: '来源',
    createdAt: '创建时间',
    updatedAt: '更新时间',
    machine: '机器',
    noMachine: '不绑定机器（留空）',
    kind: '负载类型',
    enabled: '启用',
    engine: '引擎',
    model: '模型关联（modelCardId，可空）',
    modelHint: '可选择已有模型卡或直接输入；留空表示暂不关联模型。未知模型原名由 Agent 上报后在列表展示。',
    modelName: 'Agent 上报模型原名',
    port: '端口',
    portHint: '可空；填写时为 1–65535。',
    endpoint: 'Endpoint',
    endpointPlaceholder: 'http://host:port/path 或 ws://host:port',
    endpointHint: '人工维护的规范访问地址，支持 http/https/ws/wss；留空表示未维护。',
    regInfo: '注册扩展信息（regInfo JSON）',
    regInfoHint: 'JSON 对象，承载 group/description/method/backendKey/settings 等元数据；probeKey、vramGb 由系统派生/运行时承载，保存时会被移除。',
    regInfoParseError: 'regInfo JSON 解析失败：{error}',
    workloadTitle: '所选机器 workload 摘要（只读）',
    workloadEmpty: '该机器+端口未匹配到 Agent workload。',
    workloadAddress: '地址',
    workloadHealth: '健康路径',
    workloadVram: '显存',
    svcTitle: '声明负载 / 服务',
    svcHint: 'pipeline 为必选项 —— 它是负载均衡的调度对象。其余负载按实际推理服务填写。',
    locked: 'pipeline 为必选项 —— 它是负载均衡的调度对象',
    testTitle: 'Agent 验证',
    testHint: '可直接保存；“验证并保存”会先保存台账，再下发 health_check。验证失败不回滚已保存内容，可稍后重试。',
    saveDirect: '直接保存',
    verifySave: '验证并保存',
    saveInProgress: '保存中…'
  },
  validation: {
    badPort: '{kind} 端口非法 —— 留空或填写 1–65535 的数字（允许单位数）。',
    badEndpoint: 'Endpoint 非法 —— 留空或使用 http/https/ws/wss 开头的合法 URL。',
    badRegInfo: 'regInfo 必须是合法的 JSON 对象（{error}）。',
    dupPort: '该主机上端口 {port} 重复（{kind}）。',
    required: '必填',
    badId: '仅限字母、数字与中划线（字母/数字开头）。',
    dupId: '已存在',
    saveFailed: '保存失败 —— 请检查输入或后端状态后重试。'
  },
  test: {
    step1: '注册中心连通性 —— {machine}',
    step2: '已下发健康检查指令（health_check）—— 等待机器端 Agent',
    step3: 'Agent 握手 · 本机服务健康探测（兼容旧 verify_service 回执）',
    running: '测试中…',
    ok: '通过',
    fail: '失败',
    back: '返回修改',
    run: '重新验证',
    pass: '验证通过 —— {id} 已通过 Agent 校验。',
    failed: '在等待窗口内未检测到 {machine} 对 {id} 的有效回执；服务台账已保存，可稍后重试验证。'
  },
  toast: {
    ok: 'Agent {machine} 已验证 {id} —— 服务健康检查通过',
    fail: 'Agent {machine} 对 {id} 验证失败 —— 台账已保留，可稍后重试',
    all: '全部服务关联已通过 Agent 验证',
    allResult: 'Agent 验证通过 {ok}/{total} 条服务关联',
    collected: '经 Agent 采集了 {n} 条机器-模型关联的启动参数',
    collectedResult: '经 Agent 采集：{ok}/{total} 台机器成功，共 {count} 条关联',
    saved: '服务已保存',
    created: '服务已创建',
    deleted: '服务 {id} 已删除（部署关联一并删除，命令历史保留）',
    deleteFailed: '删除服务失败',
    collectFailed: '采集失败'
  }
}
