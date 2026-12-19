// Pipeline Management (design 2026-12-01 §5.2/§5.3). Key set must match zh-CN/pipelineManage.ts (enforced by i18n.spec).
export default {
  title: 'Pipeline Management',
  desc: 'Templates and per-profile pipelines in one registry. Templates are configuration sources; machine-linked pipelines are live projections. Pipeline rows record their source template for traceability.',
  tabs: { pipelines: 'Pipelines', templates: 'Templates' },
  tabHint: {
    pipelines: 'One row per profile — machines resolve to these rows via the profile fallback chain (machine → cluster baseline → prod). Rows are never templates.',
    templates: 'Named pipeline documents. Any pipeline row can be saved as a template; applying a template writes it into a profile draft.'
  },
  col: {
    pipeline: 'Pipeline',
    profile: 'Profile',
    schema: 'Schema',
    nodes: 'Nodes',
    rev: 'Draft rev',
    template: 'Source template',
    machines: 'Machines',
    updatedAt: 'Updated',
    desc: 'Description',
    usage: 'Usage'
  },
  source: { direct: 'Settings' },
  usage: { unreferenced: 'Unreferenced', versions: '{v} row(s) · {m} machine(s)' },
  action: { edit: 'Settings', saveAsTemplate: 'Save as template', applyDraft: 'Use as draft', newTemplate: 'New template' },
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
    inUse: 'This template is referenced by pipeline rows and cannot be deleted.',
    inUseDetail: 'Referenced by: {detail}',
    guide: 'Switch the referencing pipelines to another source (Settings or another template) first; deletion becomes available once no pipeline row references it.',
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
    tplRow: 'Editing template — saving updates the template; use "Use as draft" to land it on a profile.'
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
    outside: 'Not per-machine dispatchable — change it in the pipeline settings draft',
    warning: 'Restarting interrupts in-flight sessions on this instance.',
    ok: 'Dispatch accepted — target {id}'
  },
  error: { load: 'Load failed: {msg}', nameConflict: 'Template name already exists', notFound: 'Target does not exist' },
  // Template workspace (prototype console-refactor-demo.html pt.* block, 2026-12-03).
  pt: {
    search: 'Search templates…',
    new: 'New template',
    noresults: 'No template matches the filter.',
    scene: 'Scene',
    scenes: { meeting: 'Meeting', edge: 'Low-latency edge', visual: 'Visual assistant', exp: 'Experimental' },
    schemaLegacy: 'This template is still a v1 document. Upgrade it to PipelineSpec v2 before visual configuration.',
    ws: {
      pipeline: 'Pipeline',
      globals: 'Global params',
      models: 'Model bindings',
      services: 'Service bindings',
      doc: 'Document',
      hint: {
        pipeline: 'Backbone VAD → STT → LLM → TTS with attachable nodes. Select a block or node to edit its backend, attach point and settings; stage parameters are edited with the bound model.',
        globals: 'Process-level (runtime.*) and per-pipeline (pipelines.<name>.*) parameters. Each field shows the recommended value and where it lives in the document.',
        models: 'pipe_pipeline ↔ mdl_registry mapping: every stage block binds one model card (mdl_card.model_id) through its backend (mdl_backend.backend_name); parameters follow the backend param_schema.',
        services: 'pipe_pipeline ↔ mdl_service mapping: every stage block, attached node and the pipeline process bind the service that runs them on a machine (mdl_service.service_id).',
        doc: 'The PipelineSpec v2 document generated from this template — the single source of truth written into a profile draft by "Use as draft".'
      }
    },
    save: 'Save template',
    validate: 'Validate',
    saved: 'Template "{name}" saved',
    dirty: 'Unsaved changes',
    conflict: 'The template was modified concurrently; reloaded the latest content',
    apply: { reco: 'Apply recommended', all: 'Apply all recommended', applied: 'Recommended values applied to {n} field(s)' },
    reco: { equal: 'Matches recommendation', diff: '{n} field(s) differ from recommendation' },
    col: {
      status: 'Status', field: 'Parameter', type: 'Type', cur: 'Current', reco: 'Recommended', def: 'Default',
      effect: 'Effect', source: 'Document path', block: 'Stage block', backend: 'Backend', model: 'Model card',
      vram: 'VRAM', target: 'Target', service: 'Service', machine: 'Machine', engine: 'Engine',
      endpoint: 'Endpoint', state: 'State', params: 'Params'
    },
    effect: { process: 'process restart', pipeline: 'pipeline restart' },
    group: {
      process: 'Process level · runtime',
      server: 'Server · runtime.server',
      worker: 'LiveKit worker · runtime.livekit_worker',
      pipeline: 'Pipeline options · pipelines.<name>.options',
      instances: 'Instance pool · pipelines.<name>.num_pipelines'
    },
    vram: { total: 'Estimated VRAM', budget: 'machine budget {g} GB' },
    unbound: 'Not bound',
    noCard: 'No model card (built-in)',
    bind: 'Bind',
    stageStatus: { online: 'Online', offline: 'Offline' },
    node: { add: 'Add node', enabled: 'enabled', disabled: 'disabled' },
    enabled: 'Enabled',
    remove: 'Remove node',
    attach: 'attach',
    onfailure: 'on failure',
    copy: 'Copy JSON',
    copied: 'Document copied to clipboard',
    tmFields: 'Mapping table pipe_pipeline_model: id · pipeline_id → pipe_pipeline.id · block_id · kind · backend_name → mdl_backend.backend_name · model_id → mdl_card.model_id · params (JSON) · recommended (JSON) · updated_at',
    tsFields: 'Mapping table pipe_pipeline_service: id · pipeline_id → pipe_pipeline.id · target (block_id / node_id / process) · service_id → mdl_service.service_id · params (JSON) · recommended (JSON) · updated_at',
    reason: {
      why: 'Basis: ',
      default: 'backend param_schema defaults + model card default_load_params',
      latency: 'latency-first preset for live conversation',
      quality: 'quality-first preset when VRAM allows',
      env: 'resolved from the environment at publish time',
      compute: 'computed: floor(VRAM × 0.85 ÷ per-slot VRAM)'
    },
    kpi: { templates: 'Templates', scenes: 'scenes', models: 'Model bindings', services: 'Service bindings', drift: 'Off recommendation', driftSub: 'params and bindings to review' },
    legend: { trunk: 'Bold = trunk stage block', attach: 'Attached node hangs under its anchor' },
    instances: 'Instances',
    inspParamsHint: 'Stage parameters are edited together with the bound model in "Model bindings" and written back to this block.',
    diag: { ok: 'Document is valid', bad: '{n} error(s) · {m} warning(s)' },
    newTitle: 'New pipeline template',
    newFrom: 'Start from',
    newBlank: 'Low-latency baseline',
    nodeAddTitle: 'Add attached node · {a}',
    backendSwitched: 'Backend switched — rebind the model and service for "{b}"',
    docSaved: 'Document replaced',
    docInvalid: 'Invalid JSON: {msg}',
    docShape: 'The document must contain blocks, pipelines and nodes mappings',
    svc: { process: 'Pipeline process', bind: 'Pick a service…' },
    g: {
      log_level: 'Log level',
      log_transcripts: 'Write transcripts to log',
      torch_num_threads: 'torch CPU threads',
      host: 'Listen host',
      port: 'Listen port',
      livekit_worker: 'LiveKit worker',
      num_pipelines: 'Instances in pool',
      device: 'Global device override',
      enable_live_transcription: 'Live transcription',
      live_transcription_update_interval: 'Live transcription interval (s)',
      enable_llm_proxy: 'Expose OpenAI-compatible LLM proxy',
      llm_proxy_connect_timeout_s: 'LLM proxy connect timeout (s)',
      detect_llm_output_language: 'Detect LLM output language'
    }
  },
  plm: {
    kpi: {
      rows: 'Pipeline rows', machines: 'Linked machines', machinesSub: 'current row ownership',
      drift: 'Snapshot drift', driftSub: 'comparison = drift', pending: 'Pending', pendingSub: 'draft awaiting deploy'
    },
    tab: { pipelines: 'Non-template pipeline rows' },
    search: 'Search name / profile…',
    col: {
      param: 'Parameter', expected: 'Expected', actual: 'Actual', draft: 'Draft',
      effect: 'Effect', drift: 'Drift', model: 'Model', service: 'Service',
      machine: 'Machine', snapshot: 'Snapshot', lastReport: 'Last report'
    },
    effect: { hot: 'Hot update', restart: 'Restart required', unknown: 'Not annotated' },
    snapshot: { match: 'Match', drift: 'Drift', offline: 'Offline', unknown: 'Unknown' },
    pub: { none2: 'No published version', unsupported: 'Release ledger retired; use revision + snapshot compare' },
    ctx: { template: 'From template {name}' },
    src: { direct: 'Direct config' },
    act: {
      validate: 'Validate', saveAsTpl: 'Save as template', saveDraft: 'Save draft',
      dispatch: 'Deploy', edit: 'Edit'
    },
    ws: {
      pipeline: 'Pipeline', globals: 'Global params', models: 'Model bindings',
      services: 'Service bindings', doc: 'Document', machines: 'Machines & snapshots'
    },
    hint: {
      pipeline: 'Blocks and nodes come from the pipeline document; empty when no document exists.',
      globals: 'Expected from profile/catalog, actual from agent reports, draft from machine drafts. Read-only here — use Edit to change.',
      models: 'Models reported by machine workloads, deduplicated.',
      services: 'Services reported by machine workloads, deduplicated.',
      doc: 'Release ledger is retired; published_status is explicitly unsupported. spec_hash is display-only and not part of comparison.',
      machines: 'Snapshot comparison uses the last ack/deploy time. Instances are display and deploy targets; pipeline ownership comes from the machine profile.'
    },
    empty: {
      pipelines: 'No pipeline rows', pipeline: 'No block definitions in the document',
      params: 'No machine-reported parameters for this pipeline', models: 'No linked models',
      services: 'No linked services', machines: 'No machines linked to this pipeline'
    },
    validate: { ok: 'Validation passed', fail: 'Validation found {count} issue(s)' },
    dispatch: {
      title: 'Deploy pipeline config',
      desc: 'Deploy the current draft of "{name}" to the selected machines.',
      confirm: 'Deploy',
      hintFull: 'Real chain: deploy → agent pull → ack → report → drift recheck. After enqueue the agent reports back asynchronously; this page does not claim success early.',
      noMachine: 'Select at least one machine first',
      ok: 'Deployed, awaiting agent report',
      step: {
        deploy: 'deploy · command enqueued',
        agentPull: 'agent pull · fetch draft',
        ack: 'ack · command acknowledged',
        report: 'report · status reported',
        driftRecheck: 'drift recheck · re-check drift'
      }
    }
  }
}
