# Security policy

ClaudeX is experimental beta software. Do not expose an instance to an untrusted network or use it to process information whose loss or disclosure would cause serious harm. Security fixes are welcome, but no software can be guaranteed vulnerability-free.

## Supported versions

Security fixes are currently considered for the latest code on the `main` branch. There are no published release versions with a separate support window yet. Use the latest commit and review changes before exposing a deployment.

## Reporting a vulnerability

Please report suspected vulnerabilities privately through GitHub's **Report a vulnerability** feature on this repository, if available. If private reporting is unavailable, contact the repository owner through the email listed on the GitHub profile and include **ClaudeX security report** in the subject. Do not publish exploit details, credentials, private data, or a proof of concept in a public issue or discussion.

Include enough detail to reproduce and assess the report safely:

- Affected commit, file, endpoint, platform, or configuration.
- Preconditions and clear reproduction steps, using test data only.
- Expected and observed behavior, including sanitized logs or screenshots if useful.
- Likely impact, affected users or deployment modes, and any suggested mitigation.

Do not include real NVIDIA keys, access tokens, session data, personal information, or another person's data. Stop testing if access to data or systems outside your own test environment appears possible. Do not attempt denial of service, destructive actions, persistence, or broad scanning.

## What to report

Examples include authentication or authorization bypass, host-header or DNS-rebinding issues, SSRF or unsafe redirects, path traversal, unsafe file handling, injection, secret exposure, cross-origin request risks, dependency vulnerabilities with a demonstrated ClaudeX impact, and data loss or unintended disclosure.

The app fetches public web pages and handles user-supplied files. Treat fetched content as untrusted. Reports involving prompt injection are most useful when they demonstrate a concrete security impact, such as unauthorized tool behavior, data exposure, or actions beyond the reporter's permissions.

## Response and disclosure

The maintainer will acknowledge reports as reasonably possible, investigate reproducible issues, and coordinate a fix and public disclosure with the reporter. Please allow time for a fix before publishing details. No response deadline, bounty, or formal service-level agreement is promised. If a report is not reproducible or is outside the project's control, the maintainer will explain that assessment when possible.

## Deployment guidance

- Keep `CLAUDEX_HOST` on loopback unless remote access is required.
- For remote access, set a unique `CLAUDEX_ACCESS_TOKEN` of at least 32 characters, use HTTPS, and restrict `CLAUDEX_ALLOWED_HOSTS` to the hostnames you serve.
- Do not trust forwarded client-IP or protocol headers unless they come from a reverse proxy you control.
- Keep `.env`, SQLite databases, backups, and generated files private. Rotate any credential that may have been exposed.
- Keep Python dependencies current and review GitHub security alerts; an alert should be assessed for actual reachability and impact in ClaudeX.
- Do not rely on client-side checks as server-side authorization. Report any path that exposes protected API or stored data without the configured token.
