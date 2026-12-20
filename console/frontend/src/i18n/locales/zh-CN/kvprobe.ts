export default {
  title: 'KV 探测调试',
  subtitle: '流式 KV 探测、决策概率、LCP 命中与引擎配置的运维调试台',
  engine: {
    reachable: '引擎可达',
    unreachable: '引擎不可达',
    unknown: '引擎状态未知'
  },
  autoRefresh: '自动刷新（5s）',
  refresh: '刷新',
  config: '参数配置',
  stat: {
    total: '事件总数',
    lcpHitRate: 'LCP 命中率',
    p50: 'Probe P50',
    p95: 'Probe P95',
    errors: '错误数',
    lastDecision: '最近决策',
    confidence: '置信度',
    noDecision: '暂无决策'
  },
  prob: {
    title: '最近决策概率',
    empty: '暂无概率数据，等待探测事件…',
    w: '等待',
    b: '附和',
    s: '发言',
    i: '打断',
    c: '继续',
    h: '保持',
    y: '让步',
    t: '接管'
  },
  filter: {
    sessionId: 'Session ID',
    sessionPlaceholder: '按 session_id 过滤',
    eventType: '事件类型',
    all: '全部类型',
    query: '查询',
    reset: '重置'
  },
  col: {
    time: '时间',
    session: 'Session',
    type: '类型',
    decision: '决策',
    confidence: '置信度',
    probeMs: 'Probe ms',
    lcp: 'LCP kept/tail',
    probs: '概率 W/B/S/I',
    ops: '操作',
    detail: '详情'
  },
  pager: {
    total: '共 {total} 条',
    size: '每页',
    prev: '上一页',
    next: '下一页'
  },
  detail: {
    title: '事件完整 Payload',
    empty: '该事件无附加 payload'
  },
  eventType: {
    partial_probe: '部分探测',
    final_probe: '最终探测',
    decision: '决策',
    error: '错误',
    lcp_invalidate: 'LCP 失效',
    overlap_probe: 'Overlap 探测'
  },
  decision: {
    WAIT: '等待',
    BACKCHANNEL: '附和',
    SPEAK: '发言',
    INTERRUPT: '打断',
    CONTINUE: '继续',
    YIELD: '让步'
  },
  drawer: {
    title: 'KV 探测参数配置',
    save: '保存并热更新',
    saving: '保存中…',
    close: '关闭',
    restartHint: '该开关需重启引擎生效',
    saved: '配置已保存，热更新结果',
    applied: '已应用字段',
    failed: '部分字段未生效',
    loadFailed: '配置加载失败',
    saveFailed: '配置保存失败',
    emptyConfig: '尚未加载到配置，表单使用空值；保存将只提交改动字段。',
    f: {
      enable: '启用流式 KV 探测',
      bridgeUrl: 'Probe Bridge 地址',
      timeout: 'Bridge 超时（ms）',
      throttle: '探测节流（ms）',
      minInterval: '最小探测间隔（ms）',
      ringSize: 'Ring 缓冲条数',
      threshold: '附和 / 决策阈值（0–1）',
      audio: '启用音频特征探测',
      overlap: '启用 Overlap 重叠段探测',
      controls: '允许探测结果控制对话轮次',
      prefetch: '启用 Prefetch 提示联动',
      lcp: '启用 LCP 前缀缓存差分',
      suffixOnly: '仅 Suffix 附加（保持请求体完整）',
      allowedHosts: '允许注入的 Host 白名单（逗号分隔）'
    }
  },
  loadFailed: 'KV 探测数据加载失败'
}
