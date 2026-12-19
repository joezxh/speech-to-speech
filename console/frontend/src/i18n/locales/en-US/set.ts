export default {
  page: { desc: 'Voice model, role prompt and call parameters of this account.' },
  retired: 'Front settings are retired. Maintain base parameters in the configuration module.',
  reset: { label: 'Reset', body: 'Every parameter goes back to its default value.' },
  err: { prompt: 'The role prompt must stay under 2 000 characters.' },
  save: 'Save the settings',
  toast: {
    saved: 'Settings saved',
    reset: 'Settings restored to the defaults',
    pushFailed: 'Settings saved, but the hot update failed: {message}',
    overridden: '{names} were overridden by the preferred field of the same group',
    notApplied: '{names} were saved but cannot be hot-updated; they apply after the next publish/restart'
  },
  notApplied: {
    hint: 'Not hot-updatable: {names}. These values are stored but only apply after the next publish/restart.'
  }
}