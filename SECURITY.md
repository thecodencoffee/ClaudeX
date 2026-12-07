# Security policy

Cloud is experimental beta software. Do not expose an instance to an untrusted network or use it to process information whose loss or disclosure would cause serious harm. No software can be guaranteed vulnerability-free.

## Supported versions

Security fixes are currently considered for the latest code on the `main` branch. No release has a separate support window yet; review the source and deployment changes before upgrading.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting feature for this repository. If it is unavailable, email **thekylex25@gmail.com** with **Cloud security report** in the subject. Do not publish exploit details, credentials, private data, or a proof of concept in a public issue or discussion.

Include the affected commit or component, safe reproduction steps using test data, expected and observed behavior, sanitized logs if useful, likely impact, and a suggested mitigation. Never include real NVIDIA keys, access tokens, session data, personal information, or another person's data. Stop testing if you may be accessing data or systems outside your own environment. Do not attempt denial of service, destructive actions, persistence, or broad scanning.

We appreciate good-faith security research conducted within this policy. We aim to acknowledge a report within seven days; that is a target, not a guaranteed service level. We will investigate reproducible reports and coordinate a fix and disclosure where appropriate.

## Data flow and security model

Cloud's browser and desktop backend is a single-tenant application. Anyone with a valid access token can access every conversation, attachment, generated file, and saved memory in that backend's local data directory. Do not share a token with people who should not have access to all of that data. Android chat history is held in Android private app storage and is not synced to the backend database.

When used, chat prompts, attachment text and images, selected conversation context, and fetched search results are sent to the configured inference endpoint. The current default is NVIDIA-hosted inference. Android sends its selected recent messages to the configured Cloud inference service, which forwards them to the selected model provider; the mobile route does not persist that conversation on the backend. Web search queries are sent to the DDGS search service and its selected backend. Page fetches originate from the Cloud server's network address. Browser and desktop conversations, evidence snapshots, settings, and generated files are stored in that backend's local SQLite/data directory. Android chat history is stored separately on the device.

## Scope

Examples in scope include authentication or authorization bypass, host-header or DNS-rebinding issues, SSRF or unsafe redirects, path traversal, unsafe file handling, injection, secret exposure, cross-origin request risks, and dependency vulnerabilities with a demonstrated Cloud impact.

Reports about local file access or self-XSS are out of scope unless they demonstrate access beyond the reporter's own account or a concrete impact on another user or system. Prompt-injection reports are most useful when they demonstrate unauthorized behavior or data exposure.

## Deployment guidance

- Bind to `127.0.0.1` by default. For Docker, publish on loopback (for example, `-p 127.0.0.1:8765:8765`) and run the image as its configured non-root user.
- For remote access, configure a unique `CLAUDEX_ACCESS_TOKEN` of at least 32 characters, set `CLAUDEX_ALLOWED_HOSTS` to the exact hostnames served, use HTTPS, and restrict access through a reverse proxy you control.
- Do not trust forwarded client-IP or protocol headers unless they come from that proxy.
- Keep `.env`, SQLite databases, backups, and generated files private. Rotate credentials that may have been exposed.
- The API applies a process-local request rate limit and an 80 MiB body limit. A multi-worker deployment has a separate in-memory limit per worker; enforce additional limits at the reverse proxy.
- Dependency alerts and security findings should be assessed for actual reachability and impact in Cloud.

GitHub's private vulnerability reporting, secret scanning, branch protection, and repository metadata are settings on GitHub and must be enabled in repository settings when available. They cannot be enabled by files in this checkout.
