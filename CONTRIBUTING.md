# Contributing to ClaudeX

Thanks for considering a contribution. ClaudeX is an experimental, local-first research assistant. Contributions should improve real behavior while preserving its privacy-conscious local setup, documented model allowlist, and honest description of what has and has not been verified.

## Before you start

- Check existing issues and pull requests for related work. For large changes, open an issue first to discuss the intended behavior and compatibility impact.
- Keep changes focused. Avoid unrelated refactors, new dependencies without a clear need, or changes to provider IDs, API contracts, database formats, and security defaults without explaining why.
- Never include API keys, access tokens, personal data, database files, generated output, or `.env` contents in a commit or issue.
- For security vulnerabilities, do not open a public issue. Follow [SECURITY.md](SECURITY.md).

## What to include in a contribution

A useful issue or pull request should explain:

1. **Problem:** what is broken or missing, and who is affected?
2. **Expected behavior:** what should happen, including important edge cases?
3. **Implementation:** what changed and why this approach fits the existing app?
4. **Evidence:** tests or manual steps performed, their results, and anything still unverified.
5. **Impact:** relevant changes to configuration, data storage, API behavior, dependencies, security, or supported platforms.

For bug reports, include the operating system, Python/runtime versions, relevant sanitized logs, and the smallest reproduction you can provide. Remove secrets and private user content first. For feature requests, describe the user outcome and constraints; a proposed implementation is helpful but optional.

## Development setup

Use Python 3.11 or newer, Node.js for the browser syntax check, and an NVIDIA API key only when testing a real inference connection. From the repository root:

```bash
python -m venv .venv
```

Activate the environment (`source .venv/bin/activate` on Linux/macOS or `.venv\\Scripts\\Activate.ps1` in PowerShell), then install the development requirements:

```bash
python -m pip install -r requirements-dev.txt
```

Copy `.env.example` to `.env` and add credentials only if you need to run the app against NVIDIA. Keep `.env` private; most automated tests use a fake client and do not need a paid API call.

## Make and validate changes

- Preserve existing behavior unless the change intentionally updates it; document compatibility or migration effects.
- Add or update focused tests for behavior changes, especially authentication, persistence, file handling, external requests, and error paths.
- Do not make a test pass by weakening its expected behavior without explaining the reason.
- Run the same checks used in CI before opening a pull request:

```bash
python -m pytest -q
ruff check app.py tools tests
node --check static/app.js
```

- If a check cannot be run, state why and identify what remains unverified.
- Update the README or other documentation when user-facing setup, configuration, limitations, or behavior changes. Keep documentation aligned with the implementation.

## Pull request checklist

- [ ] The change is focused and its motivation is clear.
- [ ] Tests cover the changed behavior and relevant failure cases.
- [ ] CI-equivalent checks were run, or remaining checks are identified.
- [ ] Documentation and configuration examples match the code.
- [ ] No credentials, user data, generated databases, or unrelated changes are included.
- [ ] Security and privacy effects are described when relevant.
