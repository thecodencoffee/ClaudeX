from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_legacy_browser_storage_keys_are_copied_to_cloud_keys():
    script = r"""
      const { migrate } = require('./static/storage-migration.js');
      class Store {
        constructor(values = {}) { this.values = new Map(Object.entries(values)); }
        getItem(key) { return this.values.has(key) ? this.values.get(key) : null; }
        setItem(key, value) { this.values.set(key, String(value)); }
      }
      const local = new Store({
        claudex_remote_url: 'https://cloud.example',
        claudex_remote_token: 'saved-token',
        claudex_display_name: 'Rhea',
        cloud_remote_url: 'https://new.example'
      });
      const session = new Store({
        claudex_local_access_token: 'local-token',
        claudex_active_conversation: 'conversation-7'
      });
      migrate(local, session);
      process.stdout.write(JSON.stringify({
        remoteUrlKept: local.getItem('cloud_remote_url') === 'https://new.example',
        remoteTokenCopied: local.getItem('cloud_remote_token') === 'saved-token',
        displayNameCopied: local.getItem('cloud_display_name') === 'Rhea',
        localTokenCopied: session.getItem('cloud_local_access_token') === 'local-token',
        conversationCopied: session.getItem('cloud_active_conversation') === 'conversation-7',
        oldValuesRemain: local.getItem('claudex_remote_token') === 'saved-token'
      }));
    """
    completed = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(completed.stdout) == {
        "remoteUrlKept": True,
        "remoteTokenCopied": True,
        "displayNameCopied": True,
        "localTokenCopied": True,
        "conversationCopied": True,
        "oldValuesRemain": True,
    }
