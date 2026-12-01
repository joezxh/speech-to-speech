// Service registry page (prototype console-refactor-demo.html#/services).
export default {
  desc: 'Registered services bound to cluster machines and model cards. Every association is verified through the machine agent (console → agent command → local pipeline → report).',
  hint: 'Registered machines ↔ registered services ↔ registered models',
  note: 'Last agent collection:',
  never: 'Never',
  empty: 'No services registered yet.',
  kpi: {
    services: 'Registered services',
    nodes: 'Machines',
    linked: 'Machine-model links',
    deployed: 'Deployed on',
    online: 'Agents online',
    verified: 'Verified links',
    unverified: 'unverified'
  },
  col: {
    id: 'Service ID', kind: 'Kind', machine: 'Machine', agent: 'Agent',
    modelId: 'Model ID', params: 'Startup params', status: 'Status',
    regInfo: 'Registration', verify: 'Verification', actions: 'Actions'
  },
  kind: {
    all: 'All', pipeline: 'Conversation pipeline', llm: 'LLM inference',
    embed: 'Embedding / RAG', jepa: 'JEPA world model', video: 'Video generation',
    speech: 'Speech', decision: 'Decision', vision: 'Vision',
    music: 'Music generation', digital_human: 'Digital human', image_gen: 'Image generation',
    stt: 'Speech recognition', tts: 'Speech synthesis', vad: 'Voice activity detection',
    ser: 'Speech emotion recognition', voiceprint: 'Voiceprint embedding', endpoint: 'API endpoint'
  },
  pager: {
    range: '{from}-{to} / {total}',
    size: 'Per page',
    prev: 'Prev',
    next: 'Next'
  },
  agent: {
    online: 'online', degraded: 'degraded', draining: 'draining', offline: 'offline', unregistered: 'unregistered',
    verified: 'verified', failed: 'failed', unverified: 'unverified'
  },
  status: {
    registered: 'Registered', draining: 'Draining', ok: 'OK', warn: 'Degraded', bad: 'Failed'
  },
  verify: 'Verify via agent',
  verifyAll: 'Verify all',
  collect: 'Collect from agents',
  add: 'Add service',
  edit: 'Edit',
  save: 'Save',
  cancel: 'Cancel',
  close: 'Close',
  form: {
    titleCreate: 'Add service',
    titleEdit: 'Edit service',
    serviceId: 'Service ID',
    serviceIdHint: 'Letters, digits and dashes (starts with a letter/digit).',
    machine: 'Machine',
    kind: 'Workload kind',
    enabled: 'Enabled',
    engine: 'Engine',
    model: 'Model',
    port: 'Port',
    vram: 'VRAM (G)',
    svcTitle: 'Declared workloads / services',
    svcHint: 'pipeline is required — it is the load-balancing target. Declare the other workloads actually served by this host.',
    locked: 'pipeline is required — it is the load-balancing target',
    testTitle: 'Agent verification',
    testHint: 'The service can only be saved after the machine agent verifies it; a failed verification never writes to the registry.'
  },
  validation: {
    badPort: 'Invalid port for {kind} — expected 2–5 digits.',
    badModel: 'Model name required for {kind}.',
    dupPort: 'Duplicate port {port} on this host ({kind}).',
    required: 'Required',
    badId: 'Use letters, digits and dashes (starts with a letter/digit).',
    dupId: 'Already exists',
    saveFailed: 'Save failed — the service was NOT written to the registry. Please retry.'
  },
  test: {
    step1: 'Registry reachability — {machine}',
    step2: 'Verification command sent — waiting for machine agent',
    step3: 'Agent handshake · local pipeline health check',
    running: 'Testing…',
    ok: 'Pass',
    fail: 'Fail',
    back: 'Edit form',
    run: 'Run verification',
    pass: 'Verification passed — {id} was verified by the agent.',
    failed: 'No valid receipt from {machine} for {id} within the window — the service was NOT saved.'
  },
  toast: {
    ok: 'Agent {machine} verified {id} — local pipeline reachable',
    fail: 'Agent {machine} unreachable for {id} — verification failed',
    all: 'All service associations verified via agents',
    allResult: 'Agent verification passed for {ok}/{total} service associations',
    collected: 'Collected startup params for {n} machine-model links via agents',
    collectedResult: 'Agent collection: {ok}/{total} machines succeeded, {count} links collected',
    saved: 'Service saved',
    created: 'Service created',
    collectFailed: 'Collection failed'
  }
}
