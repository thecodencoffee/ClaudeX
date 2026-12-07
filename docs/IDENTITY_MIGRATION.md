# CLOUD identity and compatibility audit

**Phase:** 2.2b — user-visible CLOUD rename and compatibility aliases
**Branch:** `dev`  
**Reviewed:** 2026-12-07  
**Search method:** searched tracked text files with case-insensitive matches for the old product string and its identifier prefix, checked tracked filenames, and inspected the active desktop and Android storage code plus the initial desktop commit. Binary artwork and lockfile contents were included in the tracked-path inventory; binary contents were not decoded.

This file is also the initial documented exception list for legacy identifiers. Later automated brand checks should ignore only the compatibility values explicitly listed here; they should still fail on old branding in ordinary user-facing text.

## Why data-bearing names need care

A database filename, application-data folder, Android package ID, browser-storage key, or Docker volume name acts like an address to saved information. If an upgrade changes that address, the program may create a new empty store and appear to have deleted the user's old chats, settings, or token. The old files may still exist, but the app no longer opens them. Android package IDs also determine which private app folder and installed-app identity Android uses.

The user-visible product name is now CLOUD. New `CLOUD_*` environment variables take priority; documented old names remain read-only fallbacks and produce one secret-free deprecation notice per name. Browser startup copies old saved keys only when the corresponding new key is absent and retains old values. Existing database files, Docker volumes, app IDs, signing IDs, and sidecar filenames remain stable. The desktop path gap is addressed by the copy-only migration documented below; its source remains readable.

## Every historical data location

Git history shows two desktop launcher scopes: the original `ProjectDirs::from("com", "ClaudeX", "ClaudeX")` in `196f66a`, and the current `ProjectDirs::from("com", "Cloud", "Cloud")` introduced in `03dc43b`. The active launcher uses `data/` for `CLAUDEX_DATA_DIR` and the app-data directory's `.env` for `CLAUDEX_ENV_FILE`. `directories` 6 resolves these scopes as follows; XDG overrides apply on Linux.

| Platform | Original ClaudeX app-data directory | Current Cloud app-data directory |
| --- | --- | --- |
| Linux | `$XDG_DATA_HOME/claudex` or `~/.local/share/claudex` | `$XDG_DATA_HOME/cloud` or `~/.local/share/cloud` |
| macOS | `~/Library/Application Support/com.ClaudeX.ClaudeX` | `~/Library/Application Support/com.Cloud.Cloud` |
| Windows | `%APPDATA%\\ClaudeX\\ClaudeX` | `%APPDATA%\\Cloud\\Cloud` |

In both desktop layouts the SQLite file is `<app-data>/data/claudex.sqlite3`, and the dotenv settings file is `<app-data>/.env`. The old desktop layout is supplied to the backend as a legacy candidate. The backend backs up and copies it into the current layout only when the current database/settings location has no payload.

The Python backend has also used the same path rules throughout the inspected Git history (including `196f66a`): `CLAUDEX_APP_DIR` selects `ROOT`, otherwise `ROOT` is the directory containing `app.py`; `CLAUDEX_DATA_DIR` selects `DATA`, otherwise `DATA` is `<ROOT>/data`; `CLAUDEX_ENV_FILE` selects the dotenv file, otherwise it is `<ROOT>/.env`; and SQLite is always `<DATA>/claudex.sqlite3`. Thus browser/source runs use `<checkout>/data/claudex.sqlite3` and `<checkout>/.env` by default. Desktop runs override both database and dotenv locations with the platform paths in the table.

### Migration behavior and rollback

At desktop startup the backend checks the old platform app-data location. An empty/missing current location is populated by first creating a timestamped backup under `<current-app-data>/legacy-backups/`, then staging a copy. It checks SQLite integrity and the row counts of conversations, messages, memories, and attachments, and parses the copied `.env` before installing. The old folder is never moved, deleted, or written. A marker and verified staging copy let a restart finish an interrupted install. Existing current data is never overwritten; when both locations contain data, Cloud keeps using the current location and reports that both exist. If verification fails, startup stops with a secret-free error in the desktop window and appends that same safe message to `<current-app-data>/data-migration.log`.

To roll back, close Cloud and launch the prior build; it will continue using the still-present ClaudeX app-data directory. To carry changes made after migration back to the old build, first make independent timestamped copies of both app-data directories, then copy the current `data/claudex.sqlite3` and `.env` into a separate restore candidate for the old directory. Verify that candidate (`PRAGMA integrity_check` and the four row counts) before replacing anything in the old directory. Keep the original old directory backup until the prior build opens and the chats/settings are confirmed. Never delete the current Cloud directory as part of rollback.

## Inventory and implemented action

“Persistent dependency” means a user setting, token, database, installed package, volume, or previously saved artifact can depend on this value. Line numbers refer to the reviewed checkout at this commit. Ranges group occurrences of the same identifier in the same file; they do not imply that the whole range has an old-name occurrence on every line.

| File and line(s) | What the identifier is | Persistent dependency? | Implemented action / compatibility decision |
| --- | --- | --- | --- |
| `.env.example:1` | Product name in the sample configuration comment | No | Rename now |
| `.env.example:8,12,15–16,18`; `Dockerfile:5–8`; `app.py:77,82–86,209,212,215,231,279,609,635,643,1152,2418,2485–2486`; `apps/desktop/iced/src/main.rs:201–202,231–234`; `apps/desktop/src-tauri/src/lib.rs:64–65,86–89`; `.github/workflows/ci.yml:39–40`; `README.md:58,167,183–184,222,224,235,244`; `CHANGES.md:14`; `SECURITY.md:32`; `docs/ARCHITECTURE_AUDIT.md:32,79,85`; `tests/test_model_controls.py:22,446,454,462,487,536,543,690,692` | Legacy `CLAUDEX_` environment variables: `APP_DIR`, `STATIC_DIR`, `DATA_DIR`, `ENV_FILE`, `HOST`, `PORT`, `ACCESS_TOKEN`, `ALLOWED_HOSTS`, `LOG_LEVEL`, `API_KEY`, `BASE_URL`, and `MEMORY_MODEL`. They configure paths, network binding, auth, logging, credentials, endpoint, and memory extraction. | Yes. `.env`, deployment manifests, scripts, and existing user environments can contain these names. | Implemented: `CLOUD_` names are primary; old names are read-only fallbacks; a new value wins when both exist; one secret-free deprecation notice is emitted per legacy name. Examples and docs use new names. |
| `app.py:47,789,1233,2424`; `tools/file_services.py:569`; `tools/research.py:326`; `tools/web_search.py:198` | Logger name, PDF fallback filename, thread names, temporary-directory prefix, persisted experiment algorithm label, and worker-thread prefix | Mixed. A logger name may be used in log filters; generated PDF names and the numerical algorithm label can be saved or visible. Temporary/thread names are runtime-only. | Implemented: new generated PDF names and runtime-only thread/temp names use CLOUD; the logger name and stored algorithm ID remain legacy aliases. Existing generated files and saved algorithm values are not rewritten. |
| `app.py:87`; `README.md:272,276`; `.gitignore` patterns for SQLite | SQLite file `data/claudex.sqlite3` and backup instructions | Yes. Contains browser/desktop conversations, memories, attachments, research records, and other user data. | Keep as legacy identifier. Do not rename or move the database in the identity phase. |
| `apps/desktop/iced/src/main.rs`; initial desktop implementation in commit `196f66a` used `ProjectDirs::from("com", "ClaudeX", "ClaudeX")` | Operating-system desktop application-data directory, containing `data/claudex.sqlite3` and `.env` | Yes. | Keep the old directory readable; the startup migration creates a timestamped backup, verifies a copy into the Cloud path, and never overwrites an existing destination. |
| `apps/android/Cargo.toml:2,20–21`; `apps/android/AndroidManifest.xml:3,16`; `apps/android/Cargo.lock:764`; `apps/android/src/lib.rs:528–529` | Android application/package ID `com.claudex.android`, native library name `claudex_android`, crate name, and private `connection.json`/`conversations.json` files | Yes. Android uses the package ID to identify the installed app and its private data. | Keep as legacy identifier. Do not change application ID, native library ID, or signing identity as part of the visible rebrand. |
| `apps/desktop/iced/Cargo.toml:2`; `apps/desktop/package.json:2`; `apps/desktop/package-lock.json:2,8` | Active desktop Rust crate and private npm package names | No user data is keyed by these names in the current launcher. The package name may be used by build/cache tooling. | Rename now in metadata if needed for the CLOUD-only product identity; update lock metadata consistently. This is not a storage migration. |
| `apps/desktop/iced/build.rs:8,10`; `apps/desktop/iced/src/main.rs:130,214,216`; `build_desktop_backend.py:36,43,51` | Packaged Python backend executable name and cleanup/build glob | No direct user-data dependency, but launcher and packaging must agree on the filename. Existing installations may contain the old sidecar. | Rename with alias: build the new artifact while the launcher can still find the old artifact during transition. Do not delete a usable old executable as a side effect of an upgrade. |
| `apps/desktop/src-tauri/Cargo.toml:2,14`; `apps/desktop/src-tauri/Cargo.lock:350`; `apps/desktop/src-tauri/tauri.conf.json:5`; generated Android Gradle/manifest/theme identifiers under `apps/desktop/src-tauri/gen/android/` | Stale, currently unconfigured Tauri package and Android namespace/application ID (`com.claudex.desktop`) | Potentially, if someone built/installed this scaffold previously; it is not the configured active desktop/Android implementation according to `apps/desktop/README.md`. | Keep identifiers as legacy for installed-data/signing compatibility. Rename visible labels in generated scaffold only if it is retained as a buildable artifact; do not treat it as the active Android app. |
| `apps/desktop/src-tauri/gen/android/app/src/main/res/values/strings.xml:2–3` | Old product name in stale scaffold app labels | User-visible only if this dormant generated app is built. | Rename now if the scaffold remains in the tracked project; leave the application ID untouched. |
| `.github/workflows/ci.yml:38` | Ephemeral CI container name `claudex-ci`; workflow also uses legacy environment variables at lines 39–40 | No user data; container is disposable. | Rename now for clarity; use the new preferred environment names in the workflow. |
| `README.md:85,88–89` | Old checkout directory and GitHub clone URL | No saved app data; these are the documented source/repository address. | Rename now to the current CLOUD repository URL and directory name. |
| `README.md:181` | Example Docker named volume `claudex-data` | Yes if a user followed the example: Docker retains data under the volume name. | Keep as legacy identifier in upgrade instructions, or explicitly mount the existing volume when showing a new command. Never imply a newly named volume automatically contains the old data. |
| `static/app.js:3–4,19,25,28,55,321,331,356–357,359–360,365,433–434,441,456,472`; `static/index.html:11–12,25–26` | Browser `localStorage`/`sessionStorage` keys: `claudex_remote_url`, `claudex_remote_token`, `claudex_local_access_token`, `claudex_display_name`, and `claudex_active_conversation` | Yes. The keys hold the server origin, access token, display name, and current conversation ID. | Implemented: startup copies each old value only when the new key is absent, retains old keys, and all writes use new names. `cloud_selected_project` remains unchanged. Node-backed migration tests cover saved settings/token preservation and new-key precedence. |
| `static/index.html:13,31–32`; `static/app.js:431,445–446` | Webview globals and `claudex-remote-ready` event used to hand remote-connection state between inline startup code and the app script | No durable data, but both sides must agree during an upgrade. | Implemented: new globals/event are canonical; old globals/event are emitted/read as documented compatibility aliases. |
| `static/index.html:130,138`; `static/app.css:133`; `scripts/install_gentoo.sh:10`; `.github/ISSUE_TEMPLATE/bug_report.yml:2`; README checkout lines above | Visible settings label, server URL placeholder, layout comment, installer output, and issue-template description | No stored user data. | Rename now. |
| `static/claude-mark.svg`; `static/index.html:40,55,80`; `static/app.css:15–16`; `static/app.js:145` | Existing logo asset path and CSS/DOM class identifiers such as `claude-mark` | Asset URL may be cached/bookmarked by a browser; CSS class names are internal selectors. The artwork itself must be reviewed separately before changing it. | Keep the old asset URL available as a legacy alias if a new asset path is introduced. Class names can remain as internal legacy identifiers until safely updated with all selectors in the same change. Do not infer that the SVG filename proves the visible artwork should be replaced. |
| `static/app.js:109` | Internal placeholder prefix used while parsing math | No persistent dependency; this is a temporary in-memory token. | Rename now; not an externally visible product identity. |
| `tests/test_model_controls.py:10` and later test references to the `claudex` imported module alias | Test-only Python variable name for `import app as claudex` | No persistent dependency; tests import the real `app.py` module. | Rename now to a neutral name such as `cloud_app` when updating the tests. |
| `tests/test_model_controls.py:530` and assertions for old storage/environment identifiers | Tests explicitly asserting compatibility keys or environment names | Test fixture only, but it protects the compatibility contract. | Keep exact legacy literals in compatibility tests and identify them as allowed legacy references; tests must assert new-name precedence and old-name fallback, not force an unsafe deletion. |
| `docs/ARCHITECTURE_AUDIT.md:32,79,85`; this inventory | Documentation listing currently supported environment names and compatibility identifiers | No runtime state, but future maintainers depend on accurate instructions. | Implemented: this document records the canonical names, compatibility aliases, data-preservation behavior, and stable identifiers. |

## Alias register to preserve

This is the implemented compatibility register. Each source-level compatibility alias is marked with a `legacy alias` comment. The test suite checks visible surfaces against this register.

| Legacy value | Compatibility behavior required |
| --- | --- |
| All `CLAUDEX_*` variables enumerated in the inventory | Read the corresponding `CLOUD_*` variable first; use this value only when the new one is unset. Emit one deprecation notice without printing its value. |
| `data/claudex.sqlite3` | Continue opening this exact file; do not create a new database as a replacement. |
| Initial desktop data scope `com / ClaudeX / ClaudeX` | On desktop startup, copy from this location only when the new location is empty/missing; timestamp backup and verify before install. Keep the old source untouched and readable. |
| Android package `com.claudex.android`, library `claudex_android`, and app-private files | Keep installed app identity and storage access stable. |
| Stale Tauri identifier `com.claudex.desktop` | Keep unchanged for compatibility with any prior installation/signing identity; do not confuse it with the active Android package. |
| Docker volume `claudex-data` | Continue mounting the user's existing volume in migration commands. |
| Browser keys `claudex_remote_url`, `claudex_remote_token`, `claudex_local_access_token`, `claudex_display_name`, `claudex_active_conversation` | Read saved values and preserve tokens/settings when copying to the new key; retain old values and use new keys for all writes. |
| Webview globals/event with the `CLAUDEX_REMOTE`/`claudex-remote-ready` names | Keep transition aliases in the webview bridge; new names are canonical. |
| Backend sidecar filename `claudex-backend` (and `.exe`) | Allow the launcher to locate an already-installed old sidecar while packaging adopts the new name. |
| Existing PDF filenames and research records containing `claudex-document` or `claudex_grid_compare_v1` | Leave existing generated files and database records readable; new defaults can use CLOUD names. |
| Static asset URL `/static/claude-mark.svg` | Keep serving the existing file path if references move to a new canonical filename. |

## Implemented environment aliases

`CLOUD_*` is canonical. For each entry, the listed old name remains a fallback; when both are configured, CLOUD wins. Legacy values are logged by variable name only, never by value.

| Canonical name | Legacy alias(es) |
| --- | --- |
| `CLOUD_APP_DIR` | `CLAUDEX_APP_DIR` |
| `CLOUD_STATIC_DIR` | `CLAUDEX_STATIC_DIR` |
| `CLOUD_DATA_DIR` | `CLAUDEX_DATA_DIR` |
| `CLOUD_ENV_FILE` | `CLAUDEX_ENV_FILE` |
| `CLOUD_HOST` | `CLAUDEX_HOST` |
| `CLOUD_PORT` | `CLAUDEX_PORT` |
| `CLOUD_ACCESS_TOKEN` | `CLAUDEX_ACCESS_TOKEN` |
| `CLOUD_ALLOWED_HOSTS` | `CLAUDEX_ALLOWED_HOSTS` |
| `CLOUD_LOG_LEVEL` | `CLAUDEX_LOG_LEVEL` |
| `CLOUD_API_KEY` | `CLAUDEX_API_KEY`, `NVIDIA_API_KEY` |
| `CLOUD_BASE_URL` | `CLAUDEX_BASE_URL` |
| `CLOUD_MEMORY_MODEL` | `CLAUDEX_MEMORY_MODEL` |
| `CLOUD_MODEL` | `NVIDIA_MODEL` |
| `CLOUD_REASONING_EFFORT` | `NVIDIA_REASONING_EFFORT` |
| `CLOUD_AUTO_THINK` | `AUTO_THINK` |
| `CLOUD_AUTO_MEMORY` | `AUTO_MEMORY` |
| `CLOUD_COUNCIL_REVIEWER_LOGIC_MODEL` | `COUNCIL_REVIEWER_LOGIC_MODEL` |
| `CLOUD_COUNCIL_REVIEWER_SYSTEMS_MODEL` | `COUNCIL_REVIEWER_SYSTEMS_MODEL` |
| `CLOUD_LEGACY_DATA_DIR` | `CLAUDEX_LEGACY_DATA_DIR` |
| `CLOUD_LEGACY_ENV_FILE` | `CLAUDEX_LEGACY_ENV_FILE` |
| `CLOUD_MIGRATION_STATUS_FILE` | `CLAUDEX_MIGRATION_STATUS_FILE` |

## Implemented browser aliases

| Legacy alias | Canonical key / behavior |
| --- | --- |
| `claudex_remote_url` | `cloud_remote_url`; copied only if the new key is absent |
| `claudex_remote_token` | `cloud_remote_token`; copied only if the new key is absent |
| `claudex_local_access_token` | `cloud_local_access_token`; copied only if the new key is absent |
| `claudex_display_name` | `cloud_display_name`; copied only if the new key is absent |
| `claudex_active_conversation` | `cloud_active_conversation`; copied only if the new key is absent |
| `__CLAUDEX_REMOTE_API__` | `__CLOUD_REMOTE_API__`; both assigned during transition |
| `__CLAUDEX_REMOTE_MODE__` | `__CLOUD_REMOTE_MODE__`; both assigned during transition |
| `claudex-remote-ready` | `cloud-remote-ready`; both events dispatched/listened for compatibility |

## Stable legacy identifiers

These names intentionally remain because they identify existing persisted data, installed applications, build artifacts, or bookmarked resources. They are not product display names.

| Legacy identifier | Reason retained |
| --- | --- |
| `data/claudex.sqlite3` | Existing database path; changing it would create an empty store |
| `claudex-data` | Existing Docker named volume can contain user data |
| `com.claudex.android`, `claudex_android` | Android installed app/private data and native library identity |
| `com.claudex.desktop` | Dormant Tauri scaffold identity; preserve any prior install/signing compatibility |
| `claudex-backend` / `claudex-backend.exe` | Existing packaged desktop sidecar filename |
| `claudex-document` | Historical generated document filename; new default uses CLOUD |
| `claudex_grid_compare_v1` | Persisted research algorithm ID; historical records must remain readable |
| `claudex` logger name | Existing log-filter compatibility |
| `/static/claude-mark.svg` and `claude-mark` selectors | Existing asset URL and selectors retained for cached clients/bookmarks |
| `claudex-desktop`, `claudex-android`, `claudex_lib`, `claudex` | Build/native identifiers not presented as product display text; changing them is outside the user-visible rename |

The assistant system prompts now identify it as CLOUD, state that it is an AI and not human, disclaim Claude/Anthropic affiliation, and use the configured model ID when answering model identity questions (or say when the model is unknown). README technical sections were retained; only product-visible wording, repository clone address, and environment-variable examples were updated.

Step 2.2a and Step 2.2b are complete in this checkout. Do not proceed to Steps 2.3 or 2.4 until the user reviews this checkpoint. Desktop upgrade validation against a copy of real legacy data remains a manual test.
