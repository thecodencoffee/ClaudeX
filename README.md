# CLOUD — NVIDIA Nemotron Research Workspace

CLOUD is a local-first research assistant with a Python backend, a browser interface, a Rust desktop client, and an Android client. Chat inference uses NVIDIA-hosted Nemotron models. The project includes persistent conversations, web search, source retrieval, symbolic mathematics, streamed answers, and research tools.

This is an independent research assistant powered by NVIDIA-hosted Nemotron models. It is not affiliated with Anthropic and does not use Anthropic Claude models. Model quality, API limits, web coverage, and tool reliability depend on the selected NVIDIA model and endpoint access.

**Privacy model:** browser and desktop conversation data are stored in the local CLOUD backend's SQLite data directory. Android conversation history is stored in Android's private app storage. Android sends the selected conversation context to the configured CLOUD inference endpoint, which forwards it to the selected model provider; the mobile inference route does not save that conversation on the backend. Provider requests are not on-device inference. Use a local model endpoint if prompts must not be sent to a hosted model provider.

**Project docs:** [Changelog](CHANGES.md) · [Contributing](CONTRIBUTING.md) · [Security policy](SECURITY.md) · [MIT License](LICENSE)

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
| `apps/android/` | Rust/Slint Android client; stores history on-device and uses the stateless Python inference API over HTTPS. |
| `requirements*.txt` | Runtime, development, and desktop packaging dependencies. |
| `build_desktop_backend.py` | Packages the Python backend sidecar for desktop builds. |
| `data/` | Local database and generated files for browser/server runs; do not commit user data. |

> **Status: experimental beta.** Core browser chat and research workflows are implemented, but release hardening and platform verification remain in progress. Do not rely on it for critical work or expose it publicly without an HTTPS reverse proxy and a strong access token.

## Features

| Area | What CLOUD provides |
| --- | --- |
| Chat modes | Chat, Research, and Council modes with streamed responses. |
| NVIDIA inference | Allowlisted NVIDIA Nemotron endpoints, model-specific reasoning controls, and local API-key storage in `.env`. |
| Web research | One DDGS `auto` search call, parallel page fetching, visible activity, and saved per-turn source snapshots. |
| Council | Two concurrent reviewer calls, with partial-review status when a reviewer is unavailable. Reviewer output is treated as a hypothesis for the lead model to assess. |
| Math and experiments | Restricted SymPy operations and repeatable formula comparisons over a bounded input range. |
| Conversation history | SQLite-backed conversations, messages, research events, and memory in the local browser/desktop backend. |
| Projects | Create local projects and filter or group browser/desktop conversations; deleting a project leaves its conversations unfiled. |
| Memory | Reviewable, deletable long-term notes; extraction prompt excludes secrets and sensitive categories. |
| Files | PDF, DOCX, XLSX, PPTX, text/code, HTML, and image uploads; image understanding requires the Super VL model. |
| Browser/desktop output | Markdown, code, MathJax equations, horizontally scrollable tables, and downloadable PDFs. |
| Desktop | Iced shell for Windows and Linux; Linux builds require WebKitGTK 4.1 development files. |
| Android | Native Slint client for Android phones and tablets; stores chats in private app storage and streams inference responses. |

## NVIDIA models available in CLOUD

These are the four model IDs currently allowlisted in `app.py` (checked against NVIDIA Build on 2026-11-18). Availability, rate limits, and API behavior depend on NVIDIA and the account's endpoint access.

| Display name | NVIDIA model ID | Intended use in CLOUD | Effort options |
| --- | --- | --- | --- |
| Nemotron 3.5 Lightning (default) | [`nvidia/nemotron-3.5-lightning-30b-a3b`](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b) | General chat, research, and tool workflows. | Low, Medium, High, Extra, Max |
| Nemotron 3 Ultra | [`nvidia/nemotron-3-ultra-550b-a55b`](https://build.nvidia.com/nvidia/nemotron-3-ultra-550b-a55b) | Deep reasoning and demanding multi-step tasks. | Off, Medium, High |
| Nemotron 3.5 Bolt | [`nvidia/nemotron-3.5-bolt-e4b`](https://build.nvidia.com/nvidia/nemotron-3.5-bolt-e4b) | Lightweight text chat and tool workflows. | Off, On |
| Nemotron 3.5 Super VL | [`nvidia/nemotron-3.5-super-vl-120b-a12b`](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b) | Image and document understanding as well as text. | Off, Low, High |

The model picker exposes the four IDs in the application allowlist. For another NVIDIA model ID or an OpenAI-compatible service, set `CLOUD_MODEL` and optionally `CLOUD_BASE_URL` in the server environment. For example, Ollama can use `CLOUD_MODEL=llama3.2` and `CLOUD_BASE_URL=http://localhost:11434/v1`; a local Ollama instance does not need an API key. Other endpoints may use `CLOUD_API_KEY`. Custom IDs are configured on the server and do not appear in the model picker. NVIDIA's [live model catalog](https://build.nvidia.com/models?q=nemotron) may include other models.

Council reviewer models are configured separately from the chat model picker:

| Reviewer | Default NVIDIA API model ID |
| --- | --- | --- |
| Assumptions and logic | `nvidia/nemotron-3-ultra-550b-a55b` |
| Implementation and systems | `nvidia/nemotron-3.5-bolt-e4b` |

Override these defaults with `CLOUD_COUNCIL_REVIEWER_LOGIC_MODEL` and `CLOUD_COUNCIL_REVIEWER_SYSTEMS_MODEL` in `.env`. Reviewer endpoint availability depends on NVIDIA account access. Council can complete with partial reviews. Reviewer calls add latency and API usage.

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

Clone the repository, then enter the `Cloud` directory:

```bash
git clone https://github.com/thecodencoffee/Cloud.git
cd Cloud
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On Ubuntu, install Python and venv first with `sudo apt install python3 python3-venv`. Other distributions need Python 3.11+ and its venv support.

### Install on macOS

Install Python 3.11+ (for example, from python.org), clone the repository and open Terminal in the project directory, and run:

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

Start the application once and use **Settings** to paste your key, or create `.env` manually.

On Linux or macOS:

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
notepad .env
```

Example:

```env
CLOUD_API_KEY=nvapi-your-real-key
CLOUD_MODEL=nvidia/nemotron-3.5-lightning-30b-a3b
CLOUD_REASONING_EFFORT=Medium
CLOUD_AUTO_THINK=true
CLOUD_AUTO_MEMORY=true
```

Never publish `.env`, paste the key into a chat, commit it to Git, or put it in browser JavaScript.

### Start CLOUD

On Linux or macOS:

```bash
source .venv/bin/activate
python app.py
```

On Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
python app.py
```

Open **http://127.0.0.1:8765** in your browser. If `CLOUD_ACCESS_TOKEN` is configured, the browser asks for it and keeps it in session storage for that tab.

## Docker

Build the image from the repository root:

```bash
docker build -t cloud:local .
```

Run it with persistent data, your NVIDIA key, and a unique access token (at least 32 characters):

`claudex-data` is a legacy alias for the Docker volume; keep it to reuse an existing volume's saved data.

```bash
docker run --rm -p 127.0.0.1:8765:8765 \
  -v claudex-data:/data \
  -e CLOUD_API_KEY=nvapi-your-real-key \
  -e CLOUD_ACCESS_TOKEN=replace-with-a-random-token-that-is-at-least-32-characters-long \
  -e CLOUD_ALLOWED_HOSTS=localhost,127.0.0.1 \
  cloud:local
```

Open **http://127.0.0.1:8765**. The browser will ask for the access token. The named Docker volume keeps the database and generated files when the container stops. This example publishes only on the local machine; remote access needs HTTPS and reverse-proxy configuration. Do not put real keys or tokens in a committed file.

## Desktop app (experimental; Linux and Windows)

The Iced shell is written in Rust and runs the existing Python/FastAPI backend locally. The server binds to a free loopback port chosen at launch. On first launch after the data-directory change, CLOUD makes a timestamped backup and verified copy of an existing desktop database and `.env` into the CLOUD app-data directory; it leaves the original folder intact. Browser mode continues to use the project `data/` directory and `.env`. See [the identity migration guide](docs/IDENTITY_MIGRATION.md#every-historical-data-location) for exact locations and rollback steps.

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
| Android phones | Native Rust/Slint app. Keeps chat history in Android private app storage and uses the stateless `/api/mobile/chat` inference endpoint. Supports local chat listing/creation and streamed text replies. Physical-device verification is still pending. |
| Android tablets | Uses the Android app and Slint screen. Tablet-specific layout tuning and physical-device verification are still pending. |
| iOS | Not supported or included. |

The Android app does not run or bundle the Python backend. A CLOUD inference service must be reachable over HTTPS. On first launch, enter its HTTPS origin and access token. The token and local chat history are kept in Android private app storage. Chat creation and retrieval happen only on the device. For inference, the app sends the selected recent messages to `/api/mobile/chat`; that route streams a response without writing the conversation to the backend database. The configured inference provider still receives the prompt. Older chats created by earlier Android versions remain in the backend's local database and are not automatically imported into the new on-device history. Remote API requests require the configured token; the server refuses non-loopback binding without a token of at least 32 characters. Native HTTP requests do not use browser CORS.

The Android client is experimental and does not yet include all desktop features, including file attachments, generated files, research tools, and full settings management. Android packaging and device verification are still pending; no APK has been built.

For remote access, set `CLOUD_HOST=0.0.0.0`, generate and set a unique `CLOUD_ACCESS_TOKEN` of at least 32 characters, and configure `CLOUD_ALLOWED_HOSTS` with the exact served hostnames. Keep the service behind HTTPS and a reverse proxy you control; do not expose plain HTTP. Start with `CLOUD_HOST=0.0.0.0 python app.py`. The same token is used by remote clients and must be rotated on the server and devices together. The API enforces the token on non-loopback requests regardless of the Uvicorn command.

Generate a token with `python3 -c 'import secrets; print(secrets.token_urlsafe(48))'` and save it as `CLOUD_ACCESS_TOKEN` on the server.

The Android project is in `apps/android`. Build prerequisites are Android API 35, NDK r30 or later, the Rust Android targets, and `cargo-apk2`. Install the Cargo tools and targets with:

```bash
cargo install cargo-apk2 --locked
rustup target add aarch64-linux-android armv7-linux-androideabi x86_64-linux-android
```

From `apps/desktop`, `npm run android:dev` builds, installs, and launches on a connected device; `npm run android:build` creates a release APK. Deploying the Python service and signing any eventual release package remain separate operations.

The server binds to `127.0.0.1` by default. Remote API requests require the configured bearer token; put remote access behind HTTPS and a carefully configured reverse proxy. Host headers are restricted to loopback hosts by default. For a named domain, set `CLOUD_ALLOWED_HOSTS=localhost,127.0.0.1,example.com` in the process environment or `.env` before starting the server. Use your actual hostname and do not include a scheme or port.

## Conversation context limits

The full chat remains visible and stored locally. Model context uses up to the latest 26 messages and an approximate 24,000-token budget; older turns are removed first, the latest user turn is retained, and the response activity reports omitted messages. Messages over 14,000 characters keep their beginning and end with an omission notice; stored messages remain unchanged. Token counts are estimates because model tokenizers differ.

## How persistent memory works

1. Every user and assistant message is stored in the local SQLite conversation database.
2. After a response, if Persistent memory is enabled, a background task asks the configured memory model (a smaller Nemotron endpoint by default) to identify up to two durable, useful facts explicitly stated by the user. Set `CLOUD_MEMORY_MODEL` to override it.
3. The extraction prompt excludes secrets and sensitive personal categories.
4. Saved items appear under **Persistent memory**. You can delete an individual item or clear the entire memory store.
5. Up to 40 saved memories are selected from the newest 500 using shared keywords with the current message, within an approximately 12,000-character memory budget. This simple ranking can miss useful memories. The full history of other conversations is retained in SQLite but is not sent to each prompt.

Memory extraction is model-generated and imperfect. Review the memory panel and delete anything you do not want retained. Disable Persistent memory in Settings to stop new memory extraction; existing memories remain until deleted.

## Web-search and fetch behavior

- `web_search` makes one DuckDuckGo Search (`ddgs`) `auto` backend call, then fetches returned result pages in parallel. `parallel_search` is a legacy tool name for the same `auto` backend; it does not query several independent providers. It is available in normal Chat mode; users do not need to switch to Research. `parallel_search` performs discovery only, and `get_results` fetches up to eight selected URLs concurrently. Search provider failures are surfaced as failed tool events rather than represented as empty research.
- `fetch_data` fetches public HTML and plain-text pages, extracts readable text, and returns the source URL/title/time to the model.
- Pages disallowed by `robots.txt` are blocked. RFC 9309 treats any 4xx response as an unavailable policy; server errors and other lookup failures fail closed. Policy results are cached per host for ten minutes.
- This is not a whole-internet crawler. It does not bypass authentication, paywalls, CAPTCHAs, rate limits, robots rules, or JavaScript-only access controls. Public text-based PDFs are extracted (up to 80 pages); scanned/image-only PDFs and other binary documents are not supported. Research activity records actual search queries/results, page fetches, and calculations. Evidence snapshots and numerical experiment inputs/outputs persist. Job execution itself still depends on an open server process and is not resumable after a server restart.
- Search snippets are discovery hints; CLOUD should fetch important pages and cite sources actually used.

## Evidence and experiments

Open a conversation to see its evidence ledger. `discovered` means only a search result was available; `partial` means fetched text was clipped at the 18,000-character extraction limit; `inspected` means the extracted page text was saved within that limit. Click an entry to view the saved snapshot. Final synthesis receives the current-turn source registry; code removes external links absent from that registry and long quotations that do not match saved page text. This checks provenance and literal quotation text, not whether a source logically supports every surrounding claim.

The optional numerical experiment tool is deliberately narrow: it compares two formulas involving `x`, arithmetic, and whitelisted elementary functions on at most 101 points. It reports numerical agreement on that grid only; it does not establish a theorem or physical result.

## Mathematics

The `symbolic_math` tool uses SymPy. Supported operations are simplify, factor, expand, differentiate, integrate, solve, and limit. It uses a restricted parser; arbitrary Python expressions are not evaluated. The assistant is prompted to show derivations in LaTeX and explain assumptions.

## Data locations

- `.env` — local NVIDIA key and preferences; chmod `0600`.
- `data/claudex.sqlite3` — browser/server conversations, messages, memories. The filename is a legacy alias retained for compatibility with existing installations.
- Android private app storage — `conversations.json` holds mobile chat history; it is not synchronized to the inference service.
- `static/` — local web interface assets.

Back up `data/claudex.sqlite3` to preserve chats and memories. Back up `.env` separately and keep it secret.

Android chat history is part of the app's private data. Back it up using the device's app-backup facilities before uninstalling or moving to another device. It is not synced to the desktop database.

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
