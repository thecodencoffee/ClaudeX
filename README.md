# ClaudeX — NVIDIA Nemotron Research Workspace

ClaudeX is a local-first research assistant with a Python backend, a browser interface, a Rust desktop client, and an Android client. Chat inference uses NVIDIA-hosted Nemotron models. The project includes persistent conversations, web search, source retrieval, symbolic mathematics, streamed answers, and research tools.

This is an independent project and is not affiliated with or endorsed by Anthropic. It does not use Anthropic's Claude models. Model quality, API limits, web coverage, and tool reliability depend on the selected NVIDIA model and endpoint access.

## Project layout

| Path | Responsibility |
| --- | --- |
| `app.py` | FastAPI application, chat orchestration, API routes, model configuration, and SQLite persistence. |
| `tools/web_search.py` | Web search providers, parallel search, page fetching, and result extraction. |
| `tools/research.py` | Research tool registry, safe source retrieval, symbolic math, and numerical experiments. |
| `tools/file_services.py` | Upload parsing and PDF generation. |
| `tools/lazy_import.py` | Deferred Python imports for optional or expensive dependencies. |
| `static/` | Browser client: HTML, CSS, JavaScript, and brand assets. |
| `tests/` | API, configuration, model-control, upload, PDF, and Council tests. |
| `apps/desktop/iced/` | Rust/Iced desktop launcher for Windows and Linux; starts the Python backend and embeds the web client. |
| `apps/android/` | Rust/Slint Android client; connects to the Python backend over HTTPS. |
| `requirements*.txt` | Runtime, development, and desktop packaging dependencies. |
| `build_desktop_backend.py` | Packages the Python backend sidecar for desktop builds. |
| `data/` | Local database and generated files for browser/server runs; do not commit user data. |

> **Status: experimental beta.** Core browser chat and research workflows are implemented, but release hardening and platform verification remain in progress. Do not rely on it for critical work or expose it publicly without an HTTPS reverse proxy and a strong access token.

## Security and release fixes in this checkout

The current source includes the following review fixes. These describe the files in this checkout; they do not confirm that changes have been pushed to GitHub.

- **Remote API authentication:** loopback requests may omit a token only when `CLAUDEX_ACCESS_TOKEN` is unset. When a token is configured, API requests must send it even if a local reverse proxy makes the client appear to be loopback. The production bypass does not include `testclient`.
- **Host-header validation:** FastAPI uses `TrustedHostMiddleware`. Loopback hostnames are allowed for local use and tests; configure the allowed hosts intentionally when serving through a named domain.
- **SQLite connection cleanup:** database operations use a context helper that keeps SQLite commit/rollback behavior and closes the connection when the operation ends.
- **Message bounds and context:** incoming messages are capped at 32,000 characters and generated answers at 64,000. Older context entries beyond 14,000 characters retain their beginning and show an omission notice.
- **Settings errors:** failures writing the `.env` settings file return a clear server error instead of an unhandled exception. API-key test failures return a sanitized message.
- **Configuration reads:** `.env` is loaded at startup and after settings updates, rather than on every setting lookup.
- **Version and memory documentation:** the API version is `0.2.0`. Persistent memory currently inserts the newest 40 saved items into context; the model is instructed to use relevant ones, but the app does not rank them.
- **SSRF protection:** fetched URLs are resolved and checked against non-public IP ranges, and redirect destinations are checked again.
- **Automated checks:** GitHub Actions is configured to run pytest, Ruff, and the JavaScript syntax check on pushes and pull requests.

These checks do not mean the project has published installers or releases. The desktop and Android clients remain experimental, and the repository does not claim physical-device or cross-platform build verification.

## Features

| Area | What ClaudeX provides |
| --- | --- |
| Chat modes | Chat, Research, and Council modes with streamed responses. |
| NVIDIA inference | Allowlisted NVIDIA Nemotron endpoints, model-specific reasoning controls, and local API-key storage in `.env`. |
| Web research | Live parallel web search and fetch tools available in all chat modes, with visible activity and saved per-turn source snapshots. |
| Council | Two concurrent reviewer calls, with partial-review status when a reviewer is unavailable. Reviewer output is treated as a hypothesis for the lead model to assess. |
| Math and experiments | Restricted SymPy operations and repeatable formula comparisons over a bounded input range. |
| Conversation history | SQLite-backed conversations, messages, research events, and memory. |
| Memory | Reviewable, deletable long-term notes; extraction prompt excludes secrets and sensitive categories. |
| Files | PDF, DOCX, XLSX, PPTX, text/code, HTML, and image uploads; image understanding requires the Super VL model. |
| Browser/desktop output | Markdown, code, MathJax equations, horizontally scrollable tables, and downloadable PDFs. |
| Desktop | Iced shell for Windows and Linux; Linux builds require WebKitGTK 4.1 development files. |
| Android | Native Slint client for Android phones and tablets; connects to the remotely hosted Python backend over HTTPS. |

## NVIDIA models available in ClaudeX

These are the four model IDs currently allowlisted in `app.py` (checked against NVIDIA Build on 2026-11-18). Availability, rate limits, and API behavior depend on NVIDIA and the account's endpoint access.

| Display name | NVIDIA model ID | Intended use in ClaudeX | Effort options |
| --- | --- | --- | --- |
| Nemotron 3.5 Lightning (default) | [`nvidia/nemotron-3.5-lightning-30b-a3b`](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b) | General chat, research, and tool workflows. | Low, Medium, High, Extra, Max |
| Nemotron 3 Ultra | [`nvidia/nemotron-3-ultra-550b-a55b`](https://build.nvidia.com/nvidia/nemotron-3-ultra-550b-a55b) | Deep reasoning and demanding multi-step tasks. | Off, Medium, High |
| Nemotron 3.5 Bolt | [`nvidia/nemotron-3.5-bolt-e4b`](https://build.nvidia.com/nvidia/nemotron-3.5-bolt-e4b) | Lightweight text chat and tool workflows. | Off, On |
| Nemotron 3.5 Super VL | [`nvidia/nemotron-3.5-super-vl-120b-a12b`](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b) | Image and document understanding as well as text. | Off, Low, High |

The model picker only exposes IDs in the application allowlist. NVIDIA's [live model catalog](https://build.nvidia.com/models?q=nemotron) may include other models, but they are not automatically selectable in ClaudeX.

Council reviewer models are configured separately from the chat model picker:

| Reviewer | Default NVIDIA API model ID |
| --- | --- | --- |
| Assumptions and logic | `nvidia/nemotron-3-ultra-550b-a55b` |
| Implementation and systems | `nvidia/nemotron-3.5-bolt-e4b` |

Override these defaults with `COUNCIL_REVIEWER_LOGIC_MODEL` and `COUNCIL_REVIEWER_SYSTEMS_MODEL` in `.env`. Reviewer endpoint availability depends on NVIDIA account access. Council can complete with partial reviews. Reviewer calls add latency and API usage.

## Install on Linux, macOS, and Windows

### Requirements

- Python 3.11 or newer
- Internet access
- An NVIDIA API key from [NVIDIA Build](https://build.nvidia.com/)

Check Python:

```bash
python3 --version
```

### Install on Ubuntu or another Linux distribution

Extract the downloaded ZIP, then enter the `ClaudeX` directory:

```bash
cd ClaudeX
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On Ubuntu, install Python and venv first with `sudo apt install python3 python3-venv`. Other distributions need Python 3.11+ and its venv support.

### Install on macOS

Install Python 3.11+ (for example, from python.org), open Terminal in the extracted project directory, and run:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Install on Windows

Install Python 3.11+ from [python.org](https://www.python.org/downloads/windows/) and enable the Python launcher. In PowerShell, run:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Add your NVIDIA key

Start the application once and use **Settings** to paste your key, or create `.env` manually:

```bash
cp .env.example .env
nano .env
chmod 600 .env
```

Example:

```env
NVIDIA_API_KEY=nvapi-your-real-key
NVIDIA_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
NVIDIA_REASONING_EFFORT=Medium
AUTO_THINK=true
AUTO_MEMORY=true
```

Never publish `.env`, paste the key into a chat, commit it to Git, or put it in browser JavaScript.

### Start ClaudeX

```bash
source .venv/bin/activate
python app.py
```

Open **http://127.0.0.1:8765** in your browser.

## Desktop app (experimental; Linux and Windows)

The Iced shell is written in Rust and runs the existing Python/FastAPI backend locally. The server binds to a free loopback port chosen at launch, and its database and `.env` are stored in the operating system's ClaudeX application-data directory. Browser mode continues to use the project `data/` directory and `.env`.

Build requirements:

- Linux: Rust, Node.js/npm, Python 3.11+, GTK 3, WebKitGTK 4.1, and the distribution's Iced/Wry build prerequisites.
- Windows: Rust, Node.js/npm, Python 3.11+, Microsoft C++ Build Tools, and WebView2 Runtime.

From the repository root, create a Python environment, install `requirements-desktop-build.txt`, and run `python build_desktop_backend.py`. Then:

```bash
cd apps/desktop
npm install
npm run desktop:dev
# For an installer: npm run desktop:build
```

Build the Python sidecar separately on each target operating system; Windows binaries must be built on Windows and Linux binaries on Linux. The sidecar script rejects an executable larger than 250 MiB, but that is not a measurement of the final installer. The complete installer must be measured on each platform before claiming it meets the 200–250 MiB total-app target. The current host is missing WebKitGTK 4.1, so it cannot produce or run the Linux Iced/Wry build yet.

## Mobile and tablet (experimental)

| Target | Implementation and current scope |
| --- | --- |
| Android phones | Native Rust/Slint app. Connects to the Python backend over HTTPS; supports chat listing/creation, Chat/Research/Council modes, and streamed text replies. Physical-device verification is still pending. |
| Android tablets | Intended to use the same Android app and Slint screen. Tablet-specific layout tuning and physical-device verification are still pending. |
| iOS | Not supported or included. |

The Android app does not run or bundle the Python backend. The backend must be reachable over HTTPS. On first launch, enter its HTTPS origin and access token. The token is kept in Android private app storage and sent as a bearer credential. Remote API requests require the configured token; the server refuses non-loopback binding without a token of at least 32 characters. Native HTTP requests do not use browser CORS.

The Android client is experimental and does not yet include all desktop features, including file attachments, generated files, and full settings management. Android packaging and device verification are still pending; no APK has been built.

To expose a self-hosted backend directly, set `CLAUDEX_HOST=0.0.0.0` and a unique `CLAUDEX_ACCESS_TOKEN` of at least 32 characters in its environment or `.env`, and put the server behind HTTPS. The token is per deployment; rotate it and update connected devices together. For a reverse proxy, enable trusted proxy-header handling only for the proxy you control. Do not expose the API over plain HTTP.

Generate a token with `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'`, save it as `CLAUDEX_ACCESS_TOKEN` on the server, and start the service with `CLAUDEX_HOST=0.0.0.0 python app.py` behind your TLS reverse proxy. In the mobile app, enter the HTTPS origin and that token. The API also checks that the token is present for non-loopback requests, even if the process was started with a different Uvicorn command.

The Android project is in `apps/android`. Build prerequisites are Android API 35, NDK r30 or later, the Rust Android targets, and `cargo-apk2`. Install the Cargo tools and targets with:

```bash
cargo install cargo-apk2 --locked
rustup target add aarch64-linux-android armv7-linux-androideabi x86_64-linux-android
```

From `apps/desktop`, `npm run android:dev` builds, installs, and launches on a connected device; `npm run android:build` creates a release APK. Deploying the Python service and signing any eventual release package remain separate operations.

Alternative:

```bash
uvicorn app:app --host 127.0.0.1 --port 8765
```

The server binds to `127.0.0.1` by default. Remote API requests require the configured bearer token; put remote access behind HTTPS and a carefully configured reverse proxy. Host headers are restricted to loopback hosts by default, so configure `TrustedHostMiddleware` deliberately if using a public hostname.

## How persistent memory works

1. Every user and assistant message is stored in the local SQLite conversation database.
2. At the end of an exchange, if Persistent memory is enabled, ClaudeX asks the configured NVIDIA model to identify up to three durable, useful facts explicitly stated by the user.
3. The extraction prompt excludes secrets and sensitive personal categories.
4. Saved items appear under **Persistent memory**. You can delete an individual item or clear the entire memory store.
5. The latest 40 saved memories across the local memory store are inserted into model context on each turn; the model is instructed to use only relevant items. The application does not rank memories for relevance. The full history of other conversations is retained in SQLite but is not sent to each prompt.

Memory extraction is model-generated and imperfect. Review the memory panel and delete anything you do not want retained. Disable Persistent memory in Settings to stop new memory extraction; existing memories remain until deleted.

## Web-search and fetch behavior

- `web_search` queries independent `ddgs` providers concurrently, deduplicates results, then fetches the returned result pages live in parallel. It is available in normal Chat mode; users do not need to switch to Research. `parallel_search` performs discovery only, and `get_results` fetches up to eight selected URLs concurrently. Search provider failures are surfaced as failed tool events rather than represented as empty research.
- `fetch_data` fetches public HTML and plain-text pages, extracts readable text, and returns the source URL/title/time to the model.
- Pages that disallow retrieval through `robots.txt` are blocked. If the robots policy cannot be checked, retrieval fails closed, except when the server explicitly returns HTTP 404 for `robots.txt`.
- This is not a whole-internet crawler. It does not bypass authentication, paywalls, CAPTCHAs, rate limits, robots rules, or JavaScript-only access controls. Public text-based PDFs are extracted (up to 80 pages); scanned/image-only PDFs and other binary documents are not supported. Research activity records actual search queries/results, page fetches, and calculations. Evidence snapshots and numerical experiment inputs/outputs persist. Job execution itself still depends on an open server process and is not resumable after a server restart.
- Search snippets are discovery hints; ClaudeX should fetch important pages and cite sources actually used.

## Evidence and experiments

Open a conversation to see its evidence ledger. A result marked `discovered` has only a search snippet; `inspected` means ClaudeX fetched and stored the page text. Click an inspected entry to view the saved snapshot. Source IDs are provided to final synthesis for near-claim citations, scoped to the current turn. This records provenance but does not yet perform automated passage-to-claim entailment verification.

The optional numerical experiment tool is deliberately narrow: it compares two formulas involving `x`, arithmetic, and whitelisted elementary functions on at most 101 points. It reports numerical agreement on that grid only; it does not establish a theorem or physical result.

## Mathematics

The `symbolic_math` tool uses SymPy. Supported operations are simplify, factor, expand, differentiate, integrate, solve, and limit. It uses a restricted parser; arbitrary Python expressions are not evaluated. The assistant is prompted to show derivations in LaTeX and explain assumptions.

## Data locations

- `.env` — local NVIDIA key and preferences; chmod `0600`.
- `data/claudex.sqlite3` — conversations, messages, memories.
- `static/` — local web interface assets.

Back up `data/claudex.sqlite3` to preserve chats and memories. Back up `.env` separately and keep it secret.

## Troubleshooting

**Invalid API key / 401:** verify the key in Settings and confirm it is an NVIDIA Build API key.

**Model not found / 404:** the endpoint may not be enabled for the key, or the selected model ID may have changed. Try Nemotron 3.5 Lightning and check the current NVIDIA model catalog.

**429 / rate limit:** wait, review NVIDIA endpoint limits/usage, or select an endpoint with available quota.

**No web results:** search provider availability, connectivity, and package version can affect DDGS. Update dependencies with `pip install -U -r requirements.txt`.

**LaTeX or tables do not render:** MathJax, Marked and DOMPurify are loaded from a CDN, so the browser needs internet access for those frontend libraries. Plain Markdown remains readable if the CDN is unavailable.

## Validation

Install the development dependencies and run the backend/API and control mapping tests:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
node --check static/app.js
```

GitHub Actions runs the Python tests, Ruff linting, and the browser JavaScript syntax check on pushes and pull requests.

The chat inference test uses a deterministic fake NVIDIA client, so it checks request construction and streaming without an API key or a paid external inference call. Use Settings → Test connection to validate a real key and endpoint.

## API references

- [NVIDIA NIM LLM API reference](https://docs.api.nvidia.com/nim/reference/llm-apis)
- [NVIDIA Build model catalog](https://build.nvidia.com/models?q=nemotron)
- [NVIDIA Nemotron models](https://developer.nvidia.com/nemotron)
