// Service registry page (prototype console-refactor-demo.html#/services).
export default {
  desc: 'Registered services bound to cluster machines and model cards. Every association is verified through the machine agent (console → agent command → local pipeline → report).',
  hint: 'Registered machines ↔ registered services ↔ registered models',
  note: 'Last agent collection:',
  never: 'Never',
  empty: 'No services registered yet.',
  delete: 'Delete',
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
  field: {
    endpoint: 'Endpoint',
    serviceKey: 'Service key',
    source: 'Source',
    modelName: 'Raw model name',
    createdAt: 'Created at',
    updatedAt: 'Updated at',
    workload: 'Runtime workload (from machine agent)'
  },
  source: {
    manual: 'Manual',
    agent: 'Agent',
    seed: 'Seed'
  },
  deleteConfirm: {
    title: 'Delete service {id}?',
    content: 'This removes service row {id} on machine {machine} together with its deployment links. Machine command history is retained for audit. This action cannot be undone.',
    confirm: 'Confirm delete',
    cancel: 'Cancel'
  },
  kind: {
    all: 'All', pipeline: 'Conversation pipeline', llm: 'LLM inference',
    embed: 'Embedding / RAG', jepa: 'JEPA world model', video: 'Video generation',
    speech: 'Speech', decision: 'Decision', vision: 'Vision',
    music: 'Music generation', digital_human: 'Digital human', image_gen: 'Image generation',
    stt: 'Speech recognition', tts: 'Speech synthesis', vad: 'Voice activity detection', ser: 'Speech emotion recognition',
    voiceprint: 'Voiceprint embedding', endpoint: 'API endpoint'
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
    serviceKey: 'Service key',
    serviceKeyHint: 'Stable local identity key on the machine; defaults to the service ID on create and is read-only afterwards.',
    source: 'Source',
    createdAt: 'Created at',
    updatedAt: 'Updated at',
    machine: 'Machine',
    noMachine: 'No machine binding (empty)',
    kind: 'Workload kind',
    enabled: 'Enabled',
    engine: 'Engine',
    model: 'Model link (modelCardId, optional)',
    modelHint: 'Pick an existing model card or type freely; leave empty to skip the model link. Raw model names reported by agents are shown in the list.',
    modelName: 'Raw model name from agent',
    port: 'Port',
    portHint: 'Optional; when set must be 1–65535.',
    endpoint: 'Endpoint',
    endpointPlaceholder: 'http://host:port/path or ws://host:port',
    endpointHint: 'Canonical manually maintained address; http/https/ws/wss URLs allowed; empty means not maintained.',
    regInfo: 'Registration extra info (regInfo JSON)',
    regInfoHint: 'JSON object with group/description/method/backendKey/settings metadata. probeKey and vramGb are derived/runtime-owned and are stripped on save.',
    regInfoParseError: 'regInfo JSON parse failed: {error}',
    workloadTitle: 'Selected machine workload summary (read-only)',
    workloadEmpty: 'No agent workload matched this machine+port.',
    workloadAddress: 'Address',
    workloadHealth: 'Health path',
    workloadVram: 'VRAM',
    svcTitle: 'Declared workloads / services',
    svcHint: 'pipeline is required — it is the load-balancing target. Declare the other workloads actually served by this host.',
    locked: 'pipeline is required — it is the load-balancing target',
    testTitle: 'Agent verification',
    testHint: 'You can save directly. “Save and verify” persists the registry first, then sends a health_check. A failed verification never rolls back the saved row; retry later.',
    saveDirect: 'Save directly',
    verifySave: 'Save and verify',
    saveInProgress: 'Saving…'
  },
  validation: {
    badPort: 'Invalid port for {kind} — leave empty or use an integer from 1 to 65535 (single digits allowed).',
    badEndpoint: 'Invalid endpoint — leave empty or use a valid http/https/ws/wss URL.',
    badRegInfo: 'regInfo must be a valid JSON object ({error}).',
    dupPort: 'Duplicate port {port} on this host ({kind}).',
    required: 'Required',
    badId: 'Use letters, digits and dashes (starts with a letter/digit).',
    dupId: 'Already exists',
    saveFailed: 'Save failed — check the form or backend status and retry.'
  },
  test: {
    step1: 'Registry reachability — {machine}',
    step2: 'Health check command sent (health_check) — waiting for machine agent',
    step3: 'Agent handshake · local service health probe (legacy verify_service receipts still supported)',
    running: 'Testing…',
    ok: 'Pass',
    fail: 'Fail',
    back: 'Edit form',
    run: 'Run verification',
    pass: 'Verification passed — {id} was verified by the agent.',
    failed: 'No valid receipt from {machine} for {id} within the window; the registry row was saved and verification can be retried later.'
  },
  toast: {
    ok: 'Agent {machine} verified {id} — service health check passed',
    fail: 'Agent {machine} verification failed for {id} — registry row kept; retry later',
    all: 'All service associations verified via agents',
    allResult: 'Agent verification passed for {ok}/{total} service associations',
    collected: 'Collected startup params for {n} machine-model links via agents',
    collectedResult: 'Agent collection: {ok}/{total} machines succeeded, {count} links collected',
    saved: 'Service saved',
    created: 'Service created',
    deleted: 'Service {id} deleted (deployment links removed; command history retained)',
    deleteFailed: 'Failed to delete service',
    collectFailed: 'Collection failed'
  }
}
