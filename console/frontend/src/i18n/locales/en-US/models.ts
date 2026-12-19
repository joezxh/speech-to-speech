export default {
  desc: 'Model cards and handler parameter schemas registered from the pipeline (seed data at first boot, refreshed via sync). Single source of truth for template validation, deployment checks and hot-update field declarations.',
  kpi: {
    cards: 'Registered models',
    available: 'Available',
    backends: 'Handler backends',
    schemas: 'Param schemas',
    planned: 'Planned'
  },
  sync: 'Sync all',
  synced: 'Last sync',
  never: 'never (seed only)',
  syncHint: 'agent report → console merge',
  seed: 'Seed data · exported with /internal/model-cards',
  note: 'managed_status is console-side only: sync refreshes snapshots but never overwrites management fields. Unregistered workload models warn but do not block.',
  empty: 'No models match the filter.',
  pager: {
    range: '{from}–{to} of {total}',
    size: 'Per page',
    prev: 'Prev',
    next: 'Next'
  },
  col: {
    id: 'Model ID',
    name: 'Name',
    kind: 'Kind',
    backend: 'Backend',
    weight: 'Weights',
    vram: 'Min VRAM',
    license: 'License',
    status: 'Reported status',
    managed: 'Console managed',
    repo: 'Repo ID',
    provider: 'Provider',
    notes: 'Notes',
    deployed: 'Deployed on',
    deployment: 'Deployment',
    modelNames: 'Model names',
    modelFileNames: 'Weight file names'
  },
  kind: {
    stt: 'Speech recognition',
    llm: 'Text LLM',
    tts: 'Speech synthesis',
    vad: 'Voice activity detection',
    vision: 'Vision model',
    omni: 'Omni-modal model',
    image: 'Image generation model',
    video: 'Video generation model',
    embedding: 'Embedding model',
    decision: 'Decision model',
    other: 'Other'
  },
  deployment: {
    cloud: 'Cloud',
    local: 'Local'
  },
  status: {
    available: 'Available',
    planned: 'Planned',
    deprecated: 'Deprecated'
  },
  managed: {
    on: 'Enabled',
    off: 'Disabled',
    enable: 'Enable',
    disable: 'Disable'
  },
  detail: {
    title: 'Model card · {id}',
    load: 'Default load params',
    none: 'None',
    schema: 'Handler param schema · {backend}',
    caps: 'Capabilities',
    tags: 'Service tags',
    vram: 'backend VRAM',
    readonly: 'Validation prefers this schema snapshot with legacy catalog fallback.',
    deployments: 'Machine links (agent collected) · {n}',
    nodeploy: 'No machine is running this model yet.'
  },
  schema: {
    type: 'Type',
    def: 'Default',
    choices: 'Choices',
    help: 'Help'
  },
  agent: {
    online: 'online',
    degraded: 'degraded',
    draining: 'draining',
    offline: 'offline',
    unregistered: 'unregistered',
    verified: 'verified',
    failed: 'failed',
    unverified: 'unverified',
    verify: 'Verify via agent',
    collect: 'Collect from agents',
    collected: 'Collected startup params for {n} machine-model links via agents'
  },
  edit: {
    open: 'Edit',
    title: 'Edit model metadata · {id}',
    save: 'Save metadata',
    saving: 'Saving…',
    backend: 'Backend',
    hint: 'Pick a suggested value or type your own.',
    locked: 'Reported by pipeline / Agent; read-only in console.',
    primaryKind: 'Primary kind',
    kindsHint: 'One model can support multiple kinds; the primary kind is always included on save.',
    modelNamesHint: 'Cloud API model names, separated by semicolons, e.g. gpt-4o-transcribe;whisper-1',
    modelFileNamesHint: 'Local weight directories or file names, semicolon-separated; maps running models to registry cards',
    defaultVoices: 'Default voices',
    defaultVoicesPlaceholder: 'e.g. Aiden, Cherry, Ethan (comma or newline separated)',
    defaultVoicesHint: 'Saved into the voice library (source=builtin) and immediately pickable; an existing voice of the same name only gets its model link filled in.',
    defaultVoiceLanguage: 'Default voice language',
    saved: 'Metadata saved for {id}',
    failed: 'Save failed: {message}'
  },
  collect: {
    title: 'Collect models from agents',
    desc: 'Select machines in the current cluster and dispatch a collection command. Results upsert by model ID; console edits remain available afterwards.',
    cluster: 'Current cluster',
    none: 'No machines in the current cluster.',
    all: 'Select all',
    clear: 'Clear',
    count: '{n} selected',
    start: 'Start collection',
    busy: 'Collecting…',
    result: 'Collection complete · {ok} ok / {bad} degraded · {added} added / {changed} changed',
    degraded: 'Degraded machines: {ids}',
    failed: 'Collection failed: {message}'
  },
  syncResult: {
    open: 'Sync result',
    title: { all: 'Full sync result', agents: 'Agent sync result' },
    status: { ok: 'Success', partial: 'Partial', failed: 'Failed', empty: 'No result' },
    statusHint: {
      ok: 'All machines reported successfully and the data is up to date.',
      partial: 'Some machines were degraded or reported conflicts — review the details below.',
      failed: 'No machine reported in time; no data was collected this run.',
      empty: 'No sync has run yet, or there is nothing to display.'
    },
    total: 'Total models',
    changed: 'Changed records',
    machines: 'OK / machines',
    added: 'Added',
    updated: 'Updated',
    removed: 'Removed',
    machineTitle: 'Machine execution details',
    detailTitle: 'Data change details',
    col: {
      machine: 'Machine',
      state: 'State',
      cards: 'Cards',
      backends: 'Backends',
      time: 'Time',
      error: 'Error',
      action: 'Action',
      modelId: 'Model ID',
      name: 'Name',
      version: 'Version',
      source: 'Source',
      modelTime: 'Synced at'
    },
    action: { added: 'Added', changed: 'Updated', removed: 'Removed', drift: 'Conflict' },
    machine: { ok: 'Success', degraded: 'Degraded' },
    emptyMachine: 'No machines took part in this sync.',
    emptyDetail: 'No models were added, changed or removed in this sync.',
    error: 'Sync failed: {message}'
  },
  toast: {
    synced: 'Sync complete · added {a} / changed {b} / removed {c}',
    enabled: '{id} enabled for deployment',
    disabled: '{id} disabled — deployment will be rejected'
  },
  create: {
    model: 'New Model',
    title: 'Register model card manually',
    modelIdPlaceholder: 'e.g. qwen2.5-7b',
    providerPlaceholder: 'Pick a provider',
    backendPlaceholder: 'Pick a backend (optional)',
    kindPlaceholder: 'Pick a model kind',
    vramPlaceholder: 'e.g. 16',
    prefilled: 'Preselected provider "{name}" from your current filter',
    hint: 'Manually registered cards are saved with source=console_manual. A later agent report with the same model_id will overwrite it back to source=agent; manual metadata edits are preserved.',
    created: 'Model "{id}" created',
    failed: 'Create failed: {message}'
  },
  provider: {
    label: 'Provider',
    create: 'New Provider',
    edit: 'Edit Provider',
    delete: 'Delete Provider',
    needSelect: 'Please select a provider first',
    cannotEditSelf: 'The "self" provider is read-only',
    cannotDeleteSelf: 'The "self" provider cannot be deleted',
    created: 'Provider created',
    updated: 'Provider updated',
    deleted: 'Provider deleted',
    saveFailed: 'Save failed: {message}',
    deleteTitle: 'Delete {name}',
    deleteBody: 'Are you sure you want to delete provider "{name}"? It is associated with {count} models, which will no longer be deployable after deletion.',
    deleteFailed: 'Delete failed: {message}',
    fields: {
      providerId: 'Provider ID',
      providerIdPlaceholder: 'e.g. openai / bailian / custom',
      name: 'Display name',
      namePlaceholder: 'e.g. Alibaba Bailian',
      type: 'Type',
      apikey: 'API Key',
      apikeyHint: 'Leave blank to keep the current value',
      apikeyPlaceholder: 'Enter API Key',
      baseurl: 'Base URL',
      baseurlPlaceholder: 'https://api.example.com/v1',
      timeoutSec: 'Timeout (seconds)',
      notes: 'Notes'
    }
  },
  err: {
    load: 'Failed to load model list: {message}',
    sync: 'Sync failed: {message}',
    verify: 'Agent verification failed: {message}',
    required: 'This field is required',
    vram: 'Minimum VRAM must be a number greater than or equal to 0'
  },
  tabs: { providers: 'Providers', backends: 'Backends', cards: 'Model cards' },
  backend: {
    create: 'New backend', edit: 'Edit backend', detail: 'Backend details',
    readonly: 'Sync-owned (seed/agent): only display name, description, status, doc URL and notes are editable',
    userOwned: 'User-owned: all fields editable, agent sync skips this row',
    referenced: 'Cannot delete: referenced by {count} model card(s)',
    created: 'Backend created', updated: 'Backend updated', deleted: 'Backend deleted',
    badJson: 'Invalid JSON in {field}',
    fields: {
      backendKey: 'Backend key', kind: 'Kind', displayName: 'Display name', status: 'Status',
      configPrefix: 'Config prefix', vramMb: 'VRAM estimate (MiB)', description: 'Description',
      capabilities: 'Capabilities (JSON)', paramSchema: 'Param schema (JSON)', docUrl: 'Doc URL',
      notes: 'Notes (never overwritten by sync)', source: 'Source', params: 'Params', syncedAt: 'Synced',
      display: 'Display name'
    }
  },
  card: {
    create: 'New card', created: 'Card created',
    readonlyBackend: 'Backend is reported by pipeline/agent and read-only when editing',
    fields: { version: 'Version', deployment: 'Deployment', vram: 'Min VRAM (GB)', repoId: 'Repo ID / path' },
    err: { id: 'Card ID is required', kind: 'Pick a primary kind' }
  }
}