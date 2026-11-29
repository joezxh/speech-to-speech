export default {
  title: 'Pipeline Editor',
  tabs: { topology: 'Topology', timeline: 'Timeline' },
  timelinePlaceholder: 'Realtime observability and swimlane timeline arrive in M5',
  actions: {
    validate: 'Validate',
    publish: 'Publish',
    discard: 'Discard draft',
    upgrade: 'Upgrade to v2',
    addNode: '+ Add node',
    validatedOk: 'Validation passed',
    publishedOk: 'Published',
    canvasDraftDiscarded: 'Canvas draft discarded',
    patchDiscarded: 'Patch discarded'
  },
  status: {
    dirty: 'Unsaved changes',
    saved: 'Saved',
    offline: 'Instance offline',
    saving: 'Saving…',
    loading: 'Loading…'
  },
  inspector: {
    empty: 'Select a node to edit its parameters',
    global: 'Global',
    edge: 'Edge (read-only)',
    backend: 'backend',
    backendPlaceholder: 'Select backend',
    enabled: 'enabled',
    settings: 'settings',
    addField: 'Add',
    removeNode: 'Delete node',
    placeholder: 'Not implemented',
    key: 'key',
    value: 'value',
    keyEmpty: 'Please enter a key',
    keyExists: 'Key already exists'
  },
  node: {
    trunk: 'trunk',
    disabled: 'disabled'
  },
  diagnostics: {
    title: 'Diagnostics',
    mode: 'Validation mode',
    empty: 'No diagnostics',
    structuralWarn: 'Structural check: target instance unreachable',
    runtimeWarn: 'runtime: console package version may drift from the target engine'
  },
  publish: {
    title: 'Publish checklist',
    requiresRestart: 'Requires restart',
    hotApplicable: 'Hot-applicable',
    confirm: 'Confirm publish',
    cancel: 'Cancel',
    noStructuralChange: 'No structural change',
    nodeChanges: 'Node changes ({{count}})',
    paramChanges: 'Param changes ({{count}})',
    noChange: 'No changes'
  },
  merge: {
    title: 'Pending parameter patch',
    desc: 'Resolve the param draft before entering the canvas to avoid dual drafts.',
    merge: 'Merge into canvas draft',
    discard: 'Discard patch',
    reason: { no_param_draft: 'No param draft' }
  },
  conflict: {
    reload: 'The draft was modified concurrently; reload and retry'
  },
  error: {
    loadDraft: 'Failed to load pipeline draft',
    validate: 'Validation failed',
    diff: 'diff failed',
    publish: 'Publish failed',
    merge: 'Merge failed',
    discard: 'Discard failed'
  },
  swimlane: {
    title: 'Turn Swimlane',
    frames: 'frames',
    connected: 'Connected',
    disconnected: 'Disconnected',
    waiting: 'Waiting for engine frames…',
    noFrames: 'No replay frames',
    missing: '{{n}} frames lost (gap between engine and console)',
    reopen: 'Reopen (speculative fork)',
    notSampled: 'Not sampled',
    totalLanes: '{{n}} lanes',
    totalFrames: '{{n}} frames',
    reopens: '{{n}} reopen forks',
    mode: { realtime: 'Realtime', replay: 'Replay' },
    replay: {
      instancePlaceholder: 'instance_id',
      turnPlaceholder: 'turn_id (optional)',
      load: 'Load archive',
      total: '{{n}} frames loaded'
    },
    phase: {
      listening: 'LISTENING',
      softEnded: 'SOFT_ENDED',
      answering: 'ANSWERING',
      closed: 'CLOSED',
      failed: 'FAILED'
    },
    kind: {
      speechStarted: 'Speech started',
      speechStopped: 'Speech stopped',
      partialTranscription: 'Partial transcription',
      sttFinal: 'STT final',
      sttFailed: 'STT failed',
      audioInputCompleted: 'Audio input completed',
      responseDone: 'Response done',
      toolCallReady: 'Tool call ready',
      responseFailed: 'Response failed',
      bargeIn: 'Barge-in',
      cancel: 'Cancel',
      llmFirstToken: 'LLM first token',
      ttsFirstAudio: 'TTS first audio',
      vadDecision: 'VAD decision',
      dropStale: 'Drop stale',
      nodeError: 'Node error'
    },
    aria: {
      region: 'Pipeline turn swimlane region',
      connected: 'SSE stream connected',
      disconnected: 'SSE stream disconnected',
      missing: '{{n}} frames missing',
      lanes: 'Turn lane list',
      lane: 'Lane turn {{id}} rev {{rev}}',
      frame: '{{kind}} · seq {{seq}} · node {{node}}',
      barge: 'Barge-in marker'
    },
    drift: {
      healthy: 'Running instance matches draft version',
      restarted: 'Engine restarted (boot_id changed) — confirm draft still matches',
      offline: 'Engine offline — cannot compare versions',
      healthyShort: 'Match',
      restartedShort: 'Restarted',
      offlineShort: 'Offline'
    }
  }
}
