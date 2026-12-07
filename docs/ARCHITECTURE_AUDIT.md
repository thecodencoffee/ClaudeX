# CLOUD architecture audit and upgrade plan

**Phase:** 1 — audit only  
**Repository branch reviewed:** `dev`  
**Audit date:** 2026-12-07  
**Scope:** tracked repository inventory plus the active Python request path, browser client, desktop and Android launch/client paths, tool modules, persistence schema, configuration, tests, and current documentation. Existing uncommitted edits were present in `README.md`, `app.py`, `static/app.css`, `static/app.js`, and `static/index.html`; they were treated as part of the current checkout and not changed for this audit. The local `.env` contents were not read.

This document records what exists today before any functional changes. Names of modules proposed later are plans, not claims that those components already exist. The app is a local-first client/server application, not a fully on-device model: prompts go from the client to the configured inference service.

## 1. Stack, entry points, folders, and run commands

### Stack

| Area | Current implementation |
| --- | --- |
| Main service | Python 3.11+, FastAPI, Uvicorn, Pydantic, OpenAI Python SDK |
| Inference | NVIDIA Nemotron through NVIDIA's OpenAI-compatible Chat Completions API by default |
| Browser interface | Vanilla JavaScript, HTML, CSS, Server-Sent Events (SSE), Markdown rendering libraries loaded by the page |
| Main persistence | SQLite database in `data/`; WAL mode, schema migrations through version 3 |
| Web research | DuckDuckGo search through `ddgs`, HTTP fetching and extraction, robots checks, URL/public-network validation |
| Other tools | SymPy symbolic mathematics, bounded numerical experiment, PDF creation |
| Desktop | Rust/Iced window with `iced_wry` webview; starts a Python service process |
| Android | Rust + Slint native client; HTTP requests through `reqwest`; conversation JSON in Android-private app storage |
| Tests and automation | Pytest, coverage, Ruff, Node JavaScript syntax check, `pip-audit`, GitHub Actions, CodeQL |
| Container | Python 3.11 slim image, non-root runtime user, `/data` for runtime settings and database |

### Entry points and run commands

- Browser/server development: `./run.sh` creates `.venv` if absent, installs `requirements.txt`, and starts `python app.py`. Alternatively, activate the environment, install dependencies, then run `python app.py`. The default address is `http://127.0.0.1:8765`.
- Desktop development: from `apps/desktop`, run `npm run desktop:dev`. The Iced launcher starts the local Python backend, waits for it, and embeds the existing browser interface. Linux builds need WebKitGTK 4.1 development files; Windows uses WebView2.
- Android development: from `apps/desktop`, run `npm run android:dev` with the Android SDK/NDK and Rust targets installed and a device connected. Android connects to an HTTPS Cloud inference service; it does not run the model locally.
- Container: `docker build -t cloud .`, then run the image with a persistent volume mounted at `/data`. The image listens on port `8765` and includes a `/healthz` health check. Remote deployment requires a strong `CLAUDEX_ACCESS_TOKEN`, a matching allowed-host configuration, and TLS provided by the deployment/reverse proxy.
- Tests and CI: `python -m pytest -q`; the workflow also runs coverage, Ruff lint/format checks, `node --check static/app.js`, and `pip-audit -r requirements.txt` on Python 3.11–3.13. CI has a separate Docker build/health job.

### Folder map

| Path | Responsibility |
| --- | --- |
| `app.py` | FastAPI setup and middleware, database schema/migrations, settings, prompt/context construction, routes, tool dispatch, chat orchestration, memory extraction, SSE events |
| `static/` | Browser interface assets: `index.html`, `app.js`, `app.css`, and the current SVG mark |
| `tools/research.py` | Tool schemas plus symbolic math, numerical experiments, PDF generation dispatch, research URL policy helpers |
| `tools/web_search.py` | Web search definitions, providers, page retrieval and extraction |
| `tools/file_services.py` | Upload parsing and generated PDF support |
| `tools/lazy_import.py` | Optional/deferred imports used by tools |
| `tests/test_model_controls.py` | The current consolidated Python regression suite |
| `apps/desktop/iced/` | Active Rust/Iced desktop launcher and webview |
| `apps/desktop/src-tauri/` | Older Tauri scaffold and generated platform files; desktop README says it is not the configured Android client |
| `apps/android/` | Active Rust/Slint Android client, UI, and Android build metadata |
| `build/`, `packaging/`, `build_desktop_backend.py` | PyInstaller build specification and bundled Python sidecar preparation |
| `.github/workflows/` | CI and CodeQL workflows |
| `data/` | Local database, generated exports, and runtime state; ignored from Git |
| `docs/` | This audit is the first architecture/implementation document; the planned per-module beginner docs do not exist yet |

## 2. Current message path

### Browser and desktop

1. The user types into the UI in `static/index.html`. `static/app.js` validates the message length, uploads attachments first when present, and creates/chooses a conversation through the API.
2. The browser sends `POST /api/chat` with a conversation ID, user text, optional attachment IDs, selected mode, and thinking/memory flags. The desktop webview uses this same path because it loads the browser UI from the local backend.
3. The fetch wrapper adds a bearer access token when configured. For a local server that returns 401, it asks for the token and keeps it in browser `sessionStorage`. Remote connection details and their token are kept in `localStorage`.
4. FastAPI checks the host, request body size, write request rate, origin for state-changing requests, and access token as applicable. The route checks the API key, verifies the conversation and attachments, then persists/updates the user message in SQLite. A per-conversation in-process lock prevents two simultaneous generations for the same conversation in this process.
5. `build_context()` reads the latest 26 stored messages, attachments associated with those messages, and up to 500 newest saved memories. It ranks memories by literal word overlap with the current user message, adds up to 40 memories/12,000 characters, constructs the system prompt, appends the conversation messages, and removes oldest context until the rough budget is met.
6. The route creates an OpenAI SDK client pointed at the configured base URL (NVIDIA's endpoint by default), then calls `client.chat.completions.create(...)` with the selected model, messages, hard-coded tool schemas, `tool_choice="auto"`, `stream=True`, temperature `0.2`, max output `4500`, and model-specific reasoning controls.
7. Provider deltas are consumed on the server. Content and partial tool calls are accumulated; tool requests run on the server and their outputs are appended to the next model request. This repeats for at most 8 tool rounds or 120 seconds. Search results and verified fetched pages are recorded in SQLite. Citation checking runs on the final assembled answer.
8. The server then emits the final assistant text in SSE `token` events, in 96-character chunks, saves the full answer and finishes with `done`. The browser's SSE parser handles status, tool, reviewer, memory, token, error, and completion events. `renderAssistant()` updates the message display, and the conversation sidebar reloads.

**Streaming distinction:** the provider response uses streaming internally, and status/tool activity events can reach the browser during generation. However, assistant text tokens are buffered on the server until the tool loop and final citation check are done; only then does the server send those chunks to the browser. Therefore the visible answer is not currently live token-by-token provider streaming.

### Android

The Slint app keeps its own conversation list in a JSON file in private app storage. It sends the current messages to `POST /api/mobile/chat` with an HTTPS origin and bearer token. That route builds a short, separate system message, calls the selected provider with `stream=True`, and emits text SSE events. It does not store that mobile conversation in the server's SQLite database. Android does not currently share browser projects, memory, attachments, research, or Council features.

## 3. API key collection, storage, and use

### Current behavior

- In the browser, the user enters a key in the Settings form. The page sends it over same-origin HTTPS/HTTP to `POST /api/settings`; it is not returned from `/api/config`, which exposes only `has_api_key`.
- The server validates the shape, writes `NVIDIA_API_KEY` to the configured `.env` file, attempts mode `0600`, and loads the setting into the server process. The data directory is set to `0700` and the SQLite file to `0600` where the operating system permits those modes.
- `get_api_key()` reads `CLAUDEX_API_KEY` first and falls back to `NVIDIA_API_KEY`. `nvidia_client()` uses that key in the OpenAI SDK client. With default configuration the base URL is `https://integrate.api.nvidia.com/v1`; the key is used for model inference and the connection test.
- The Android client stores a server URL and Cloud access token, not the NVIDIA provider key. Inference is performed by the configured Cloud service.
- Logging uses a formatter that redacts strings matching NVIDIA key and Bearer-token patterns. API errors from the chat path are generally converted to generic user-facing messages.

### Security findings to carry into later phases

1. **Provider destination is configurable.** `CLAUDEX_BASE_URL` can replace the NVIDIA API base URL with an arbitrary compatible endpoint. Consequently the current implementation does not guarantee that the API key is sent only to NVIDIA, despite the target security rule. Do not silently remove this compatibility option; the later security design must decide how to preserve user setups while making the destination explicit and safe.
2. **Local storage protects against other ordinary accounts, not all local threats.** The provider key is stored in plaintext in `.env`. File mode restrictions help on Unix-like systems, but do not provide encryption at rest, protect against same-account malware, or guarantee equivalent ACLs on every platform.
3. **Remote service is a shared single-tenant application.** The remote token is a shared bearer secret. SQLite tables are not partitioned by authenticated user, and the request identity is not mapped to per-user data. A remote deployment with multiple users would share access to the same conversations and saved memories; it is not multi-user-isolated authentication.
4. **TLS is outside the Python server's default listener.** `python app.py` defaults to loopback, but a network-bound/reverse-proxy deployment must terminate HTTPS correctly. Bearer tokens and request bodies must not cross an untrusted network in cleartext.
5. **Web access token is browser storage.** The remote token is in `localStorage` and persists; the local token is in `sessionStorage`. Same-origin script compromise could access stored tokens. Remote configuration and local display preferences are also stored in browser storage.
6. **Destination and endpoint need allowlisting.** If an arbitrary base URL is configured, the provider key may leave the intended NVIDIA destination. The default path is correct, but configuration is a meaningful trust boundary.

The audit did not read the local `.env` file and did not print or test any credentials.

## 4. Prompt and context construction

The main system prompt is the `SYSTEM_PROMPT` constant in `app.py`. It mixes identity, research behavior, file handling, citation instructions, output formatting, tool safety, and coding answer style in one inline string. `build_context()` copies that string as the first system message, optionally appends an auto-think block and a plain-text memory block, then appends the conversation turns. Council mode appends reviewer summaries to that same system message.

There is no prompt layer loader, prompt composer module, few-shot set, model-specific compact prompt, dynamic date/weekday injection, language detector/injection, or prompt debugging command. There is also no formal prompt privacy setting. The current prompt has a specific instruction not to expose hidden chain-of-thought; the user sees status and tool activity labels instead.

## 5. History, memory, and context limits

### Web and desktop history

- Messages are saved in the SQLite `messages` table and associated with a `conversations` row. Database foreign keys cascade conversation deletion to messages and attachments. Projects group conversations without changing message ownership.
- Conversation history is returned to the UI in full (the API lists up to 100 conversations), but the model receives at most the newest 26 messages. This is a silent count cap in `build_context()`; additional older messages are omitted without a summary. A separate character cap shortens individual messages over 14,000 characters by keeping their beginning and end and inserting an omission marker.
- The approximate prompt limit is 24,000 tokens, estimated as one token per four text characters, plus an estimate of 4,096 tokens for each image. Oldest history is removed to fit; an oversized latest text message is shortened at both ends. Current code emits a context-truncated status for omitted older messages, but it does not retain a summary of those turns.
- These caps are product policy, not model context limits. They can be much smaller than the advertised endpoint window.

### Memory

Memories are plain rows in the `memories` SQLite table with `content`, `category`, and timestamp. After a chat, an optional background model call extracts candidate durable details from the user message and assistant response. The extractor uses a separate inline prompt and a configured/default Nemotron model. Users can view and delete entries in Settings. On the next chat, up to 500 recent rows are ranked by word overlap with the current user message; up to 40 entries and 12,000 characters are injected into the prompt.

This is a real persistence/read/write path, but it has no file-per-subject structure, formal privacy-rule module or deterministic blocklist for sensitive categories, and it does not prove every saved fact was directly stated by the user. Ranking is lexical, not semantic. User control exists through the UI's view/delete/clear controls.

## 6. Supported Nemotron profiles and API behavior

The four models below are in the current UI configuration. NVIDIA's hosted model pages describe maximum model/API context capacity; actual endpoint deployment, account limits, and prompt plus output budgets may be lower. The app does not query a model for its available context window and currently uses a generic 24,000-token estimate for every profile.

| Model ID | Context documented by NVIDIA | Input and tool capability | Current request behavior |
| --- | --- | --- | --- |
| `nvidia/nemotron-3.5-lightning-30b-a3b` | Up to 1M tokens | Text; function calling supported | Chat Completions, tool schemas, reasoning budget passed as `extra_body.reasoning_budget`, provider `stream=True`. NVIDIA's hosted page demonstrates streamed calls. |
| `nvidia/nemotron-3-ultra-550b-a55b` | Up to 1M tokens in the model card/hosted listing; some self-host deployment examples default to 256K unless explicitly configured | Text; function calling supported | Chat Completions, tool schemas, `reasoning_effort` value `none`/`medium`/`high`, provider `stream=True`. Hosted examples show streamed calls. |
| `nvidia/nemotron-3.5-bolt-e4b` | Up to 64K for NVIDIA's WCE endpoint | Text; supports asynchronous tool calling through the standard OpenAI tools structure. NVIDIA documents one tool invocation per assistant turn and a pending-task lifecycle. | Chat Completions, tool schemas, thinking enabled through `extra_body.chat_template_kwargs.enable_thinking`, provider `stream=True`. The app's synchronous tool loop does not implement the documented asynchronous pending-job lifecycle, so that behavior is not supported end to end. Per-model stream compatibility has not been independently exercised in this audit. |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | NVIDIA's hosted Build endpoint lists 262K; its model card says up to 1M, and deployment can vary | Text, image, and video model; function calling supported | Chat Completions, tool schemas, `reasoning_effort` value `none`/`low`/`high`, provider `stream=True`. The app supplies uploaded image data only when this model is selected; it does not send video. Hosted examples demonstrate streaming. |

NVIDIA references (checked 2026-12-07): [Lightning model card](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/modelcard) and [hosted specifications/example](https://build.nvidia.com/nvidia/nemotron-3.5-lightning-30b-a3b/build); [Ultra model card](https://build.nvidia.com/nvidia/nemotron-3-ultra-550b-a55b/modelcard) and [hosted specifications/example](https://build.nvidia.com/nvidia/nemotron-3-ultra-550b-a55b); [Bolt model card and asynchronous tool-call contract](https://build.nvidia.com/nvidia/nemotron-3.5-bolt-e4b/modelcard); [Super VL hosted specifications/example](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/build) and [Super VL model card](https://build.nvidia.com/nvidia/nemotron-3.5-super-vl-120b-a12b/modelcard).

These are provider-documented capacities and features, not local benchmark results. No per-model instruction-following or latency evaluation is currently recorded by this repository.

## 7. Preservation checklist (future regression requirements)

The following working behaviors should remain available after the proposed upgrade. Each item should eventually have a deterministic test or an integration test appropriate to its boundary.

| ID | Behavior to preserve | Current regression evidence to add/retain |
| --- | --- | --- |
| P-01 | Browser UI starts and loads configuration/model choices | HTTP smoke test for `/`, `/api/config`; browser smoke test for model menu |
| P-02 | Local API key setup, key test, and model/effort settings persist | Settings endpoint tests with temporary env file; never assert by printing a real key |
| P-03 | Local loopback chat works without a remote token; configured remote access requires bearer token | Middleware tests for loopback, missing/invalid/valid token, host and origin rules |
| P-04 | New, rename, list, and delete conversations; edit a user message and regenerate from it | API integration tests, including rollback/deletion and message order |
| P-05 | Projects can be created, renamed, deleted, and assigned; deleting a project leaves chats unfiled | Project route integration tests with SQLite |
| P-06 | User and assistant messages persist; conversation data reloads after restart | Real temporary SQLite persistence/reopen test |
| P-07 | Context includes system prompt/current user turn, recent turns, relevant memories, and attachments within limits | Context tests for 26-turn cap, character trimming, token estimate, memory ordering, and latest-turn retention |
| P-08 | Browser and Android chat event formats remain compatible | SSE contract tests for token/status/error/done and separate Android mobile route |
| P-09 | Browser displays progress, tool activity/results, council review, and final answer; final answer is saved | Request-path test plus UI parser checks for each event type |
| P-10 | Search, page fetch, URL/robots restrictions, citation registry and citation validation work | Tool tests with controlled DNS/network fixtures and source registry assertions |
| P-11 | Council reviews run and the main answer communicates partial reviewer failures | Council tests for complete, partial, timeout, and error results |
| P-12 | Uploads enforce file-count/size/type/body limits and extract supported document text | Upload and parser tests; avoid committing uploaded user data |
| P-13 | Generated PDFs are saved, registered to their conversation, downloadable, and removed on registration failure | PDF integration test against temporary data directory |
| P-14 | Symbolic mathematics and bounded numerical experiments produce real computed results | Safe expression grammar and numerical boundary tests |
| P-15 | Memory can be listed, individually deleted, cleared, and is injected only through the context path | SQLite integration tests for CRUD and context; add privacy cases in the memory phase |
| P-16 | Existing data directories, database schema, desktop data, and Android private conversations survive upgrades | Migration/open/restart tests; explicit desktop legacy data-path fixture and Android persistence test |
| P-17 | Security middleware, size limits, security headers, redacted logs, and request origin checks remain active | Existing security tests plus negative tests for secret leakage and host bypass |
| P-18 | Desktop launches and shuts down its local backend and the webview can reach it | Desktop smoke test on supported build OS; health check and clean process shutdown |
| P-19 | Android accepts only a validated HTTPS server origin and token, streams text, and stores chat locally | Android unit/integration tests and device smoke test; no server-side chat persistence |
| P-20 | Existing static layout, settings, chat modes, attachments, and accessibility controls remain usable | Browser end-to-end regression coverage for user journeys, not only JavaScript parsing |

The current test file is `tests/test_model_controls.py`; CI also performs lint, formatting, JavaScript syntax, dependency audit, and a Docker health check. A successful syntax/build check alone does not prove these user journeys.

## 8. Capability gap analysis

“Exists” means a working current mechanism is present. “Partial” means some of the behavior exists but not the requested complete architecture or guarantees. “Missing” means no corresponding runtime component or evidence was found in the repository. The rows map to the target capabilities in Sections 3 and 4 of the supplied specification.

| Target capability | Status | What exists today / remaining gap |
| --- | --- | --- |
| 00 Identity | Partial | One inline identity prompt; there is no layered identity file, drift evaluation, private-prompt policy, or identity validator. |
| 01 Character and tone | Partial | General tone instructions in the prompt; no structured rule file or evaluations. |
| 02 Style and formatting | Partial | Markdown/path formatting and answer-shape rules exist inline; no user format persistence, language matching check, or deterministic validator. |
| 03 Reasoning and helpfulness | Partial | Research and coding guidance plus optional auto-think; model reasoning quality is not evaluated and hidden reasoning must remain private. |
| 04 Honesty and calibration | Partial | Uncertainty/citation guidance and narrow research citation checks; no broad truthfulness checks or fabricated-search claim gate. |
| 05 Safety and refusals | Partial | Generic prompt guidance and tool input checks; no explicit safety gate, refusal-style validator, or cumulative risk classifier. |
| 06 Wellbeing and sensitive topics | Missing | No dedicated crisis/eating-disorder/support route or maintained regional resource configuration was found. |
| 07 Evenhandedness and politics | Missing | No dedicated policy layer or political balance/freshness evaluations found. |
| 08 Copyright and quoting | Missing | No quote-length, repeated-source, lyrics, or poem-like validator found. |
| 09 Search and freshness | Partial | Search and fetch tools plus source tracking/citation validation exist; freshness policy is in one prompt and no broad “when search is needed” evaluator exists. |
| 10 Tool use and agent workflow | Partial | Real tools, streamed tool-call assembly, an 8-round/120-second loop, safe URL handling, and untrusted tool-result marking exist; malformed schema repair, trace/debug panel, configurable budgets, and complete async model behavior are absent. |
| 11 Memory behavior | Partial | SQLite extraction, lexical retrieval, display and deletion exist; formal privacy rules, user-stated-only guarantee, topic files, per-file read/update rules, and prompt-injection-resistant memory policy/tests are missing. |
| 12 Files and outputs | Partial | Upload extraction and PDF output exist; generic safe output-file creation for requested formats is absent. |
| 13 Mistakes and criticism | Missing | No dedicated behavior layer or targeted evals found. |
| 14 Long conversation discipline | Partial | Persistent history and trimming exist; no rolling summaries or reminder injection, and the 26-message rule currently truncates old history without summary. |
| Few-shot examples | Missing | No behavior-specific few-shot example files found. |
| Per-model compact prompt variants | Missing | Model IDs and reasoning controls exist; instruction compact variants and measured instruction-following results do not. |
| Prompt composer | Missing | `build_context()` appends one inline prompt and dynamic memory/mode text; no independent ordered layer composer or prompt debug output. |
| Context builder | Partial | Message assembly, attachment injection, rough token estimator and eviction exist inside `app.py`; no actual tokenizer and no old-turn summarization. |
| Conversation manager | Partial | SQLite message persistence and CRUD exist; lifecycle/context trimming are embedded in `app.py`, with no context summaries. |
| Agent loop | Partial | A working tool loop exists in `/api/chat`; it lacks a separate component, schema validation/repair cycle, configurable step policy and proper support for Bolt's async task contract. |
| Tool registry | Partial | Tool schemas are a hard-coded `TOOLS` list; dispatcher is a `run_tool()` chain inside `app.py`, with no registration object for timeout/safe-failure metadata. |
| `web_search` | Exists | Live search is implemented; `web_search` and a legacy duplicate name share the same search backend. |
| `web_fetch` | Exists (under current names) | `fetch_data` and `get_results` fetch public pages, extract text, and apply URL/robots controls. |
| `code_execution` | Missing | No code runner or sandbox; this must not be offered until a real isolation boundary and resource limits exist. |
| `file_create` | Partial | PDF creation is implemented; arbitrary output formats and a general outputs directory/download contract are absent. |
| `calculator` | Partial | SymPy symbolic math and bounded numeric experiments exist; no separate simple calculator/datetime tool. |
| `datetime` | Missing | The app has server timestamps internally but no model-callable datetime tool or injected current date/weekday. |
| Memory store/schema/writer/reader/privacy | Partial | One SQLite table, background extraction, and inline retrieval; target file hierarchy and privacy gate are absent. |
| Response validator | Partial | Research citations have a dedicated narrow validator; the requested broad deterministic policy checks are absent. |
| Repair loop | Missing | No targeted model repair attempt for malformed calls or response-rule failures. |
| Safety gate | Missing | No explainable pre/post generation classifier/gate exists. |
| Model client | Partial | NVIDIA/OpenAI SDK helper has timeout and two SDK retries; stream consumption and orchestration live in route functions, and per-error retry/backoff behavior is not modeled as its own component. |
| Model profiles | Partial | Four model IDs and effort mappings exist, but context, modality, tool protocol, recommended sampling, and compact prompt variant are not centrally declared. |
| Evaluations | Missing | Unit/regression tests and CI exist; no behavior eval corpus, judge, runner, baseline report, or per-model category scores. |
| Beginner module docs | Missing | README and component setup documents exist; the requested docs per module/prompt and beginner change guides do not. |

## 9. Ordered implementation plan and risks

The sequence below follows the supplied phase boundaries. Each phase should be a separate reviewable commit. Do not begin a later phase until its predecessor is documented, tested at its applicable boundary, and committed. The inventory of new files is proposed; create only files that are imported and exercised in the real path.

| Phase | Work and likely files | Main risks and controls |
| --- | --- | --- |
| 1. Audit | `docs/ARCHITECTURE_AUDIT.md` (this file). No functional code edits. | Preserve all existing working-tree changes; record actual behavior and limits rather than target-state assumptions. |
| 2. Identity compatibility and preservation tests | Audit all tracked product-facing identity and identifiers. Add explicit compatibility constants/migrations only where needed. Add focused tests in `tests/` for the preservation checklist. | Renames can strand `.env`, SQLite files, Android data, imports, and desktop directories. Back up/migrate safely, keep documented aliases, and do not rename persisted paths without migration tests. |
| 3. Prompt layers and composer | Add `prompts/00_...md` through `14_...md`, `prompts/fewshot/`, model adapter variants, a prompt composer under `core/`, tests, and beginner docs under `docs/`. | Prompt length may reduce model adherence or exceed context budgets. Avoid vendor-output copying; compare outputs through authored evals; fail clearly on missing layers. |
| 4. Context, history, and inference profiles | Add `core/context_builder.py`, `core/conversation_manager.py`, `core/model_client.py`, `core/model_profiles.py`, tests, and docs. Keep existing DB formats or make additive migrations. | Summarization can lose instructions/decisions; retries can duplicate paid calls; context windows vary by hosted deployment. Retain latest user turn/system prompt, make retries bounded, and test migration and truncation. |
| 5. Tools and agent loop | Add `core/tool_registry.py`, `core/agent_loop.py`, individual tool modules under `tools/`, integration tests/docs. Implement only code execution if a real sandbox is available; otherwise document why it is withheld. | SSRF, untrusted tool output, malformed arguments, timeouts, filesystem escape, and asynchronous job semantics. Enforce per-tool schema/time/resource bounds before execution. |
| 6. Memory | Add `memory/store.py`, schema, writer, reader, privacy rules and migration path; add privacy/persistence tests and docs. | Existing SQLite memories must not be lost. Sensitive facts or inferred facts must be blocked; persisted memory is untrusted data, never instructions. |
| 7. Validation, repair, and safety | Add `core/response_validator.py`, `core/repair_loop.py`, `core/safety_gate.py`, tests and beginner docs. | Deterministic rules can false-positive; repair attempts can leak context, consume tokens, or make answers worse. Bound repairs, log rule IDs without secrets, and preserve high-risk buffering. |
| 8. Evaluations | Add `evals/cases/`, judge, runner, reports, baseline and CI regression gate; include the preservation list. | Model outputs vary and a judge can be noisy. Keep deterministic checks first, pin model/config, record reproducible conditions, and do not make unverified scores claims. |
| 9. Documentation and final integration | Add overview, message flow, adding model/tool/rule guides, limits, per-module/prompt docs, and final report. Update existing docs to match verified behavior. | Documentation can overstate availability or security. Generate the final inventory from actual files, tests, and runtime evidence. |

### Beginner example: following one preservation item

Suppose a future prompt refactor changes `core/prompt_composer.py`. The preservation item P-07 says the latest user turn must remain in the model request. A test should create a conversation with more messages than the context limit, call the real context builder with a small test budget, and assert that (1) the first item is still the system prompt, (2) the final item is the latest user message, and (3) older items are the ones removed or summarized. If that test fails, the change is not ready to merge even if the app still opens.

## Audit conclusion

The repository already has real chat persistence, provider calls, streaming transport, research tools, attachments, PDF output, memory extraction, desktop and Android clients, and CI. The upgrade is primarily a separation, policy, privacy, model-compatibility, and evaluation project—not a blank-slate rewrite. The highest-risk foundations are preserving user data while changing identity/storage boundaries, ensuring the API key reaches only an explicitly trusted NVIDIA endpoint, retaining the current user journeys, and distinguishing what the server actually streams from what is merely buffered before display.
