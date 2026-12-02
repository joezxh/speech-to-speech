// Pipeline Management (design 2026-12-01 §5.2/§5.3). Key set must match zh-CN/pipelineManage.ts (enforced by i18n.spec).
export default {
  title: 'Pipeline Management',
  desc: 'Templates and per-profile pipelines in one registry. Templates are configuration sources; machine-linked pipelines are live projections. Publishing records the source template so every live config stays traceable.',
  tabs: { pipelines: 'Pipelines', templates: 'Templates' },
  tabHint: {
    pipelines: 'One row per profile — machines resolve to these rows via the profile fallback chain (machine → cluster baseline → prod). Rows are never templates.',
    templates: 'Named pipeline documents. Any pipeline row can be saved as a template; applying a template writes it into a profile draft.'
  },
  col: {
    pipeline: 'Pipeline',
    profile: 'Profile',
    published: 'Published',
    schema: 'Schema',
    nodes: 'Nodes',
    rev: 'Draft rev',
    template: 'Source template',
    machines: 'Machines',
    updatedAt: 'Updated',
    desc: 'Description',
    usage: 'Usage',
    lastPublished: 'Last published'
  },
  published: { none: 'never published' },
  source: { direct: 'Direct edit' },
  usage: { unreferenced: 'Unreferenced', versions: '{v} version(s) · {m} machine(s)' },
  action: { edit: 'Edit', saveAsTemplate: 'Save as template', applyDraft: 'Use as draft', newTemplate: 'New template' },
  saveAs: {
    title: 'Save pipeline as template',
    name: 'Template name',
    desc: 'Description',
    cancel: 'Cancel',
    confirm: 'Save',
    ok: 'Saved as template "{name}"'
  },
  apply: {
    title: 'Use template as draft',
    profile: 'Target profile',
    confirmOverwrite: 'The target profile already has a different draft — applying overwrites it.',
    ok: 'Template "{t}" applied to the "{p}" draft',
    schemaMismatch: 'Schema mismatch: template is v{t}, the profile draft is v{p}. Upgrade the draft schema first (v1 → v2).'
  },
  del: {
    title: 'Delete template',
    confirm: 'Delete template "{name}"? This cannot be undone.',
    inUse: 'This template is referenced by published versions and cannot be deleted.',
    inUseDetail: 'Referenced by: {detail}',
    guide: 'Release new versions from a different source (direct edit or another template); deletion becomes available once no version references it.',
    ok: 'Template deleted'
  },
  form: {
    newTitle: 'New pipeline template',
    editTitle: 'Edit template: {name}',
    name: 'Name',
    desc: 'Description',
    doc: 'Pipeline document (JSON)',
    loadFromRow: 'Load from pipeline…',
    validate: 'Validate',
    save: 'Save',
    docInvalid: 'Document is not valid JSON: {msg}',
    nameRequired: 'Template name is required'
  },
  validate: {
    ok: 'Validation passed',
    failed: '{n} error(s) · {w} warning(s)',
    mode: { engine: 'engine', runtime: 'runtime', structural: 'structural' },
    structuralNote: 'Structural validation only (engine unreachable) — a pass here is advisory.',
    profileUsed: 'Validation context profile: {p}'
  },
  diagnostics: { err: { missingBackend: 'block "{b}" is missing a usable backend "{k}"' }, warn: { unknownSetting: 'unknown setting "{k}" on "{b}" (ignored by engine)' } },
  empty: { pipelines: 'No pipeline rows', templates: 'No templates yet — save a pipeline as a template to start.' },
  ctx: {
    template: 'Source template: {name}',
    tplRow: 'Editing template — saving updates the template; publish requires "Use as draft" on a profile first.'
  },
  mach: {
    card: 'Machine context',
    profile: 'Resolved profile',
    snapshot: 'Snapshot compare (spec_hash)',
    lastReport: 'Last agent report',
    lastCommand: 'Last dispatch'
  },
  snapshot: { match: 'match', drift: 'drift', offline: 'offline', unknown: 'unknown' },
  dispatch: {
    btn: 'Dispatch to machine…',
    title: 'Dispatch configuration to {machine}',
    hot: 'Hot-update (effective on live sessions)',
    restart: 'Restart required (pipeline restart)',
    outside: 'Not per-machine dispatchable — publish to the profile instead',
    warning: 'Restarting interrupts in-flight sessions on this instance.',
    ok: 'Dispatch accepted — target {id}'
  },
  error: { load: 'Load failed: {msg}', nameConflict: 'Template name already exists', notFound: 'Target does not exist' }
}
