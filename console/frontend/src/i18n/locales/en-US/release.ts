export default {
  publish: {
    title: 'Publish',
    alertMessage: 'Publishing restarts the pipeline process',
    alertDescription: 'In-progress voice sessions will be interrupted and use the new config after reconnecting.',
    notePlaceholder: 'Change note (written into the version record and audit)',
    publishedMessage: 'v{version} is now live',
    publishedDescription: 'Took {duration}s · pool size {poolSize} · audit {auditId}',
    failed: 'Publish failed',
    close: 'Close',
    cancel: 'Cancel',
    confirm: 'Confirm publish'
  }
}
