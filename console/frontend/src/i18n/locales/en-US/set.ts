export default {
  page: { desc: 'Voice model, role prompt and call parameters of this account.' },
  reset: { label: 'Reset', body: 'Every parameter goes back to its default value.' },
  err: { prompt: 'The role prompt must stay under 2 000 characters.' },
  save: 'Save the settings',
  toast: {
    saved: 'Settings saved',
    reset: 'Settings restored to the defaults',
    pushFailed: 'Settings saved, but the hot update failed: {message}',
    overridden: '{names} were overridden by the preferred field of the same group'
  }
}