export default {
  title: 'Pipeline Editor',
  tabs: { topology: 'Topology', timeline: 'Timeline' },
  timelinePlaceholder: 'Realtime observability and swimlane timeline arrive in M5',
  actions: { validate: 'Validate', publish: 'Publish', discard: 'Discard draft', upgrade: 'Upgrade to v2' },
  status: { dirty: 'Unsaved changes', saved: 'Saved', offline: 'Instance offline' },
  inspector: {
    empty: 'Select a node to edit its parameters',
    global: 'Global',
    edge: 'Edge (read-only)'
  },
  diagnostics: { title: 'Diagnostics', mode: 'Validation mode', empty: 'No diagnostics' },
  publish: {
    title: 'Publish checklist',
    requiresRestart: 'Requires restart',
    hotApplicable: 'Hot-applicable',
    confirm: 'Confirm publish',
    cancel: 'Cancel'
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
  }
}
