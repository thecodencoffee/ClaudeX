from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VISIBLE_FILES = (
    ".env.example",
    "README.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CHANGES.md",
    "static/index.html",
    "static/app.js",
    "static/storage-migration.js",
    "apps/android/AndroidManifest.xml",
    "apps/android/src/lib.rs",
    "apps/desktop/iced/src/main.rs",
    "apps/desktop/src-tauri/src/lib.rs",
    "apps/desktop/src-tauri/Cargo.toml",
    "apps/desktop/iced/Cargo.toml",
    "apps/android/Cargo.toml",
    "apps/desktop/src-tauri/gen/android/app/src/main/res/values/strings.xml",
    ".github/ISSUE_TEMPLATE/bug_report.yml",
)
LEGACY_ALIAS_VALUES = (
    "claudex-data",
    "claudex.sqlite3",
    "claudex_remote_url",
    "claudex_remote_token",
    "claudex_local_access_token",
    "claudex_display_name",
    "claudex_active_conversation",
    "__CLAUDEX_REMOTE_API__",
    "__CLAUDEX_REMOTE_MODE__",
    "claudex-remote-ready",
    "com.claudex.android",
    "claudex_android",
    "com.claudex.desktop",
    "claudex-backend",
    "claudex-document",
    "claudex_grid_compare_v1",
    "claudex_lib",
    "claudex-desktop",
    "claudex-android",
    "claudex",
    "claude-mark",
)


def test_old_product_name_only_appears_in_documented_legacy_aliases():
    identity_doc = (ROOT / "docs/IDENTITY_MIGRATION.md").read_text(encoding="utf-8")
    for alias in LEGACY_ALIAS_VALUES:
        assert alias.lower() in identity_doc.lower(), (
            f"Undocumented legacy alias: {alias}"
        )

    for filename in VISIBLE_FILES:
        content = (ROOT / filename).read_text(encoding="utf-8")
        for alias in sorted(LEGACY_ALIAS_VALUES, key=len, reverse=True):
            content = re.sub(re.escape(alias), "", content, flags=re.IGNORECASE)
        assert re.search(r"claudex", content, re.IGNORECASE) is None, filename
