// 管线管理（设计 2026-12-01 §5.2/§5.3）。与 en-US/pipelineManage.ts 键集必须一致（i18n.spec 校验）。
export default {
  title: '管线管理',
  desc: '模板与按 profile 的管线同表管理。模板是配置来源，机器直接关联的管线是线上投影；管线行记录来源模板，便于追溯到配置来源。',
  tabs: { pipelines: '管线', templates: '模板' },
  tabHint: {
    pipelines: '每 profile 一行——机器经回落链（机器 → 集群基线 → prod）解析到这些行。机器直接关联的管线都不是模板。',
    templates: '可命名的管线文档。任何管线行都可"另存为模板"；模板经"用作草稿"落到 profile 草稿。'
  },
  col: {
    pipeline: '管线',
    profile: 'Profile',
    schema: 'Schema',
    nodes: '节点数',
    rev: '草稿版本',
    template: '来源模板',
    machines: '关联机器',
    updatedAt: '更新时间',
    desc: '描述',
    usage: '引用状态'
  },
  source: { direct: '设置' },
  usage: { unreferenced: '未被引用', versions: '{v} 行引用 · {m} 台机器' },
  action: { edit: '设置', saveAsTemplate: '另存为模板', applyDraft: '用作草稿', newTemplate: '新增模板' },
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
    inUse: '该模板仍被管线行引用，不能删除。',
    inUseDetail: '引用明细：{detail}',
    guide: '请先把引用它的管线切换到其它来源（设置或其它模板）；当没有任何管线行引用它时即可删除。',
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
    tplRow: '正在设置模板——保存即修改模板；须先"用作草稿"落到 profile 草稿。'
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
    outside: '不可逐机下发的变更——请在管线设置中修改草稿',
    warning: '重启会中断该实例的在途会话。',
    ok: '下发已受理——目标 {id}'
  },
  error: { load: '加载失败：{msg}', nameConflict: '模板名称已存在', notFound: '目标不存在' },
  // 模板工作台（原型 console-refactor-demo.html pt.* 区块，2026-12-03）。
  pt: {
    search: '搜索模板…',
    new: '新增模板',
    noresults: '没有符合筛选条件的模板。',
    scene: '场景',
    scenes: { meeting: '会议基线', edge: '低延迟边缘', visual: '视觉助手', exp: '实验性' },
    schemaLegacy: '该模板仍是 v1 文档，需先升级到 PipelineSpec v2 才能进行可视化配置。',
    ws: {
      pipeline: '管线编排',
      globals: '全局参数',
      models: '关联模型',
      services: '关联服务',
      doc: '文档',
      hint: {
        pipeline: '主干 VAD → STT → LLM → TTS，可挂接节点。点击阶段块或节点编辑后端、挂接点与设置；阶段参数随关联模型编辑。',
        globals: '进程级（runtime.*）与 pipeline 级（pipelines.<name>.*）参数，逐项给出推荐值及其在文档中的位置。',
        models: 'pipe_pipeline ↔ mdl_registry 映射：每个阶段块经后端（mdl_backend.backend_name）绑定一张模型卡（mdl_card.model_id），参数遵循后端 param_schema。',
        services: 'pipe_pipeline ↔ mdl_service 映射：每个阶段块、挂接节点及 pipeline 进程绑定在机器上运行它的服务（mdl_service.service_id）。',
        doc: '由本模板生成的 PipelineSpec v2 文档——"用作草稿"时写入 profile 草稿的唯一事实源。'
      }
    },
    save: '保存模板',
    validate: '校验',
    saved: '模板"{name}"已保存',
    dirty: '有未保存修改',
    conflict: '模板已被并发修改，已重新加载最新内容',
    apply: { reco: '应用推荐值', all: '全部应用推荐值', applied: '已应用推荐值：{n} 个字段' },
    reco: { equal: '与推荐一致', diff: '{n} 个字段偏离推荐' },
    col: {
      status: '状态', field: '参数', type: '类型', cur: '当前值', reco: '推荐值', def: '默认值',
      effect: '生效方式', source: '文档路径', block: '阶段块', backend: '后端', model: '模型卡片',
      vram: '显存', target: '绑定目标', service: '服务', machine: '机器', engine: '引擎',
      endpoint: '端点', state: '状态', params: '参数数'
    },
    effect: { process: '进程重启', pipeline: 'pipeline 重启' },
    group: {
      process: '进程级 · runtime',
      server: '服务监听 · runtime.server',
      worker: 'LiveKit Worker · runtime.livekit_worker',
      pipeline: 'Pipeline 选项 · pipelines.<name>.options',
      instances: '实例池 · pipelines.<name>.num_pipelines'
    },
    vram: { total: '预估显存', budget: '机器预算 {g} GB' },
    unbound: '未绑定',
    noCard: '无模型卡片（内置）',
    bind: '去绑定',
    stageStatus: { online: '在线', offline: '离线' },
    node: { add: '添加节点', enabled: '已启用', disabled: '已停用' },
    enabled: '启用',
    remove: '移除节点',
    attach: '挂接',
    onfailure: '失败策略',
    copy: '复制 JSON',
    copied: '文档已复制到剪贴板',
    tmFields: '映射表 pipe_pipeline_model：id · pipeline_id → pipe_pipeline.id · block_id · kind · backend_name → mdl_backend.backend_name · model_id → mdl_card.model_id · params（JSON）· recommended（JSON）· updated_at',
    tsFields: '映射表 pipe_pipeline_service：id · pipeline_id → pipe_pipeline.id · target（block_id / node_id / process）· service_id → mdl_service.service_id · params（JSON）· recommended（JSON）· updated_at',
    reason: {
      why: '依据：',
      default: '后端 param_schema 默认值 + 模型卡 default_load_params',
      latency: '面向实时对话的低延迟预设',
      quality: '显存充足时优先质量的预设',
      env: '发布时由环境变量解析',
      compute: '计算得出：floor(显存 × 0.85 ÷ 单路显存)'
    },
    kpi: { templates: '模板数', scenes: '个场景', models: '模型关联', services: '服务关联', drift: '偏离推荐', driftSub: '待复核的参数与关联' },
    legend: { trunk: '加粗 = 主干阶段块', attach: '挂接节点显示在锚点下方' },
    instances: '实例路数',
    inspParamsHint: '阶段参数随关联模型在「关联模型」中编辑，并回写到该阶段块。',
    diag: { ok: '文档校验通过', bad: '{n} 个错误 · {m} 个警告' },
    newTitle: '新增管线模板',
    newFrom: '初始文档来源',
    newBlank: '低延迟基线',
    nodeAddTitle: '添加挂接节点 · {a}',
    backendSwitched: '后端已切换——请为"{b}"重新绑定模型与服务',
    docSaved: '文档已替换',
    docInvalid: 'JSON 无效：{msg}',
    docShape: '文档必须包含 blocks、pipelines、nodes 三个映射',
    svc: { process: 'Pipeline 进程', bind: '选择服务…' },
    g: {
      log_level: '日志级别',
      log_transcripts: '记录转写文本到日志',
      torch_num_threads: 'torch CPU 线程数',
      host: '监听地址',
      port: '监听端口',
      livekit_worker: 'LiveKit Worker',
      num_pipelines: '实例路数',
      device: '全局设备覆盖',
      enable_live_transcription: '实时转写',
      live_transcription_update_interval: '实时转写刷新间隔（秒）',
      enable_llm_proxy: '开放 OpenAI 兼容 LLM 代理',
      llm_proxy_connect_timeout_s: 'LLM 代理连接超时（秒）',
      detect_llm_output_language: '检测 LLM 输出语言'
    }
  },
  plm: {
    kpi: {
      rows: '管线行数', machines: '关联机器', machinesSub: '当前管线归属',
      drift: '快照漂移', driftSub: '对比结论 drift', pending: '待处理', pendingSub: '草稿待下发'
    },
    tab: { pipelines: '非模板管线行' },
    search: '搜索管线名 / Profile…',
    col: {
      param: '参数', expected: '期望值', actual: '实际值', draft: '草稿值',
      effect: '生效方式', drift: '漂移', model: '模型', service: '服务',
      machine: '机器', snapshot: '快照', lastReport: '最后上报'
    },
    effect: { hot: '热更新生效', restart: '重启生效', unknown: '未标注' },
    snapshot: { match: '一致', drift: '漂移', offline: '离线', unknown: '未知' },
    pub: { none2: '无发布版本', unsupported: '发布台账已下线，以 revision + 快照对比为准' },
    ctx: { template: '来自模板 {name}' },
    src: { direct: '直连配置' },
    act: {
      validate: '校验', saveAsTpl: '另存为模板', saveDraft: '保存草稿',
      dispatch: '下发', edit: '编辑'
    },
    ws: {
      pipeline: '管线结构', globals: '全局参数', models: '模型绑定',
      services: '服务绑定', doc: '文档', machines: '机器与快照'
    },
    hint: {
      pipeline: '块与节点来自管线文档；文档不存在时显示空态。',
      globals: '期望值来自 profile/catalog，实际值来自 Agent 上报，草稿值来自机器草稿；本页只读，修改请点「编辑」。',
      models: '模型来自机器负载上报，去重后展示。',
      services: '服务来自机器负载上报，去重后展示。',
      doc: '发布台账已下线，published_status 显式标注不可用；spec_hash 仅展示，不参与对比。',
      machines: '快照对比按最后 ack 下发时间判定；实例仅作展示与下发目标，管线归属来自机器 profile。'
    },
    empty: {
      pipelines: '没有管线行', pipeline: '文档中没有块定义',
      params: '该管线暂无机器上报的参数', models: '暂无关联模型',
      services: '暂无关联服务', machines: '该管线暂未关联机器'
    },
    validate: { ok: '校验通过', fail: '校验发现 {count} 项问题' },
    dispatch: {
      title: '下发管线配置',
      desc: '将管线"{name}"的当前草稿下发到选中的机器。',
      confirm: '确认下发',
      hintFull: '真实链路：deploy → agent pull → ack → report → drift 回查；命令入队后由 agent 异步回执，本页不伪装已生效。',
      noMachine: '请先选择至少一台机器',
      ok: '已下发，等待 agent 回执',
      step: {
        deploy: 'deploy · 命令入队',
        agentPull: 'agent pull · 拉取草稿',
        ack: 'ack · 命令确认',
        report: 'report · 状态上报',
        driftRecheck: 'drift recheck · 回查漂移'
      }
    }
  }
}
