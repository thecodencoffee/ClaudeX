(function installCloudStorageMigration(root) {
  const aliases = [
    // legacy alias: preserve existing remote server URLs.
    ['local', 'cloud_remote_url', 'claudex_remote_url'],
    // legacy alias: preserve remote access tokens on this device.
    ['local', 'cloud_remote_token', 'claudex_remote_token'],
    // legacy alias: preserve local server tokens for the current tab.
    ['session', 'cloud_local_access_token', 'claudex_local_access_token'],
    // legacy alias: preserve the user's display name.
    ['local', 'cloud_display_name', 'claudex_display_name'],
    // legacy alias: reopen the previously active conversation.
    ['session', 'cloud_active_conversation', 'claudex_active_conversation'],
  ];

  function migrate(localStore, sessionStore) {
    for (const [kind, currentKey, legacyKey] of aliases) {
      const storage = kind === 'local' ? localStore : sessionStore;
      if (storage.getItem(currentKey) === null) {
        const oldValue = storage.getItem(legacyKey);
        if (oldValue !== null) storage.setItem(currentKey, oldValue);
      }
    }
  }

  const api = { migrate };
  root.CloudStorageMigration = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(globalThis);
