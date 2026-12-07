# Changelog

## Unreleased (API version 0.2.0)

- Preserve both the beginning and end of overlong messages, enforce an approximate context token budget, and report omitted history.
- Avoid duplicate final inference, cap tool rounds and duration, cache repeated identical tool calls, and mark tool output as untrusted.
- Bound symbolic math calculations, pin fetched connections to validated public IPs, revalidate redirects, ignore proxy environment variables, and cache robots rules.
- Apply HTTP security headers, origin checks, a process-local write rate limit, and an 80 MiB request-body limit.
- Add a public health endpoint, a non-root Docker image, Docker health checking, and custom OpenAI-compatible endpoint/model configuration.
- Run memory extraction in the background with a smaller default model, rank saved memories by shared keywords, and add structured server logs with sanitized client errors.
- Add versioned SQLite schema initialization, broader security tests, Python 3.11–3.13 CI, coverage, dependency auditing, CodeQL, Dependabot, and contribution templates.

- Require a configured access token for API requests, including requests that appear to come from loopback clients.
- Add configurable `TrustedHostMiddleware` allowed hosts through `CLAUDEX_ALLOWED_HOSTS`.
- Ensure SQLite connections close while preserving their transaction behavior.
- Bound incoming and generated message sizes, and indicate when older context is omitted.
- Handle settings-file write failures and sanitize API-key test errors.
- Load `.env` at startup and after settings changes rather than on every setting lookup.
- Select up to 40 memories from the newest 500 by shared keywords within an approximate character budget.
- Resolve public addresses, pin connections, revalidate redirect destinations, and enforce fetch size limits.
- Run pytest, Ruff, and the JavaScript syntax check in GitHub Actions.
- Add Docker packaging and document Linux, macOS, and Windows setup.
- Rebrand user-facing clients and documentation as Cloud while retaining legacy storage identifiers for upgrades.
- Keep Android chat history in private on-device storage and add stateless streaming inference that does not persist the mobile transcript on the backend.
- Document mobile prompt transmission to the configured inference service and provider.
- Add local browser/desktop projects for organizing conversations, with SQLite migration support and project filtering.

Desktop and Android builds and physical-device checks remain unverified; this changelog does not claim a published installer or release.
