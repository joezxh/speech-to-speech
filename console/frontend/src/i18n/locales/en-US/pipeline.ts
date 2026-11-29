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
  }
}
