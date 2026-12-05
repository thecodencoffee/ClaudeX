# Changelog

## Unreleased (API version 0.2.0)

- Require a configured access token for API requests, including requests that appear to come from loopback clients.
- Add configurable `TrustedHostMiddleware` allowed hosts through `CLAUDEX_ALLOWED_HOSTS`.
- Ensure SQLite connections close while preserving their transaction behavior.
- Bound incoming and generated message sizes, and indicate when older context is omitted.
- Handle settings-file write failures and sanitize API-key test errors.
- Load `.env` at startup and after settings changes rather than on every setting lookup.
- Report that memory context uses the latest 40 saved items without relevance ranking.
- Check resolved addresses and redirect destinations in the public URL fetcher to reduce SSRF risk.
- Run pytest, Ruff, and the JavaScript syntax check in GitHub Actions.
- Add Docker packaging and document Linux, macOS, and Windows setup.

Desktop and Android builds and physical-device checks remain unverified; this changelog does not claim a published installer or release.
