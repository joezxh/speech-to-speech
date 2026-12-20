export default {
  title: 'KV Probe Debug',
  subtitle: 'Streaming KV probes, decision probabilities, LCP hits and engine config ops console',
  engine: {
    reachable: 'Engine reachable',
    unreachable: 'Engine unreachable',
    unknown: 'Engine state unknown'
  },
  autoRefresh: 'Auto refresh (5s)',
  refresh: 'Refresh',
  config: 'Config',
  stat: {
    total: 'Events',
    lcpHitRate: 'LCP hit rate',
    p50: 'Probe P50',
    p95: 'Probe P95',
    errors: 'Errors',
    lastDecision: 'Last decision',
    confidence: 'Confidence',
    noDecision: 'No decision yet'
  },
  prob: {
    title: 'Latest decision probabilities',
    empty: 'No probability data yet, waiting for probe events…',
    w: 'Wait',
    b: 'Backchannel',
    s: 'Speak',
    i: 'Interrupt',
    c: 'Continue',
    h: 'Hold',
    y: 'Yield',
    t: 'Take over'
  },
  filter: {
    sessionId: 'Session ID',
    sessionPlaceholder: 'Filter by session_id',
    eventType: 'Event type',
    all: 'All types',
    query: 'Query',
    reset: 'Reset'
  },
  col: {
    time: 'Time',
    session: 'Session',
    type: 'Type',
    decision: 'Decision',
    confidence: 'Confidence',
    probeMs: 'Probe ms',
    lcp: 'LCP kept/tail',
    probs: 'Probs W/B/S/I',
    ops: 'Actions',
    detail: 'Payload'
  },
  pager: {
    total: '{total} items',
    size: 'Page size',
    prev: 'Prev',
    next: 'Next'
  },
  detail: {
    title: 'Full event payload',
    empty: 'This event has no extra payload'
  },
  eventType: {
    partial_probe: 'Partial probe',
    final_probe: 'Final probe',
    decision: 'Decision',
    error: 'Error',
    lcp_invalidate: 'LCP invalidate',
    overlap_probe: 'Overlap probe'
  },
  decision: {
    WAIT: 'Wait',
    BACKCHANNEL: 'Backchannel',
    SPEAK: 'Speak',
    INTERRUPT: 'Interrupt',
    CONTINUE: 'Continue',
    YIELD: 'Yield'
  },
  drawer: {
    title: 'KV Probe configuration',
    save: 'Save & hot apply',
    saving: 'Saving…',
    close: 'Close',
    restartHint: 'This switch requires an engine restart to take effect',
    saved: 'Configuration saved, hot-apply result',
    applied: 'Applied fields',
    failed: 'Some fields were not applied',
    loadFailed: 'Failed to load configuration',
    saveFailed: 'Failed to save configuration',
    emptyConfig: 'Configuration not loaded yet; the form uses empty values and only changed fields are submitted.',
    f: {
      enable: 'Enable streaming KV probe',
      bridgeUrl: 'Probe bridge URL',
      timeout: 'Bridge timeout (ms)',
      throttle: 'Probe throttle (ms)',
      minInterval: 'Minimum probe interval (ms)',
      ringSize: 'Ring buffer size',
      threshold: 'Backchannel / decision threshold (0–1)',
      audio: 'Enable audio feature probes',
      overlap: 'Enable overlap-segment probes',
      controls: 'Allow probes to control turn decisions',
      prefetch: 'Enable prefetch hint integration',
      lcp: 'Enable LCP prefix-cache diffing',
      suffixOnly: 'Suffix-only attachment (keep request body intact)',
      allowedHosts: 'Allowed injection host allowlist (comma separated)'
    }
  },
  loadFailed: 'Failed to load KV probe data'
}
