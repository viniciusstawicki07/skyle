# Development

English · [Português (Brasil)](../desenvolvimento.md)

Requirements: Python 3.12+, Node.js 24+, Git, and curl for POSIX hook tests. The repository contains the Python backend, the React/TypeScript frontend, scripts, documentation and the source of the trailer (`video/`). Read [CONTRIBUTING.md](../../../CONTRIBUTING.md) before opening a pull request.

## Backend

On macOS/Linux:

```sh
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
uvicorn skyle.app:criar_app --factory --reload --host 127.0.0.1 --port 8420
```

On Windows, use `python -m venv .venv` and `.venv/Scripts/python.exe -m pip install -e ".[dev]"`; run uvicorn and the tools with that virtual environment's executables. No activation script is required. Default data is `backend/data`; migrations run at startup.

```sh
pytest
pylint skyle tests
bandit -c pyproject.toml -r skyle
# After changing models:
alembic revision --autogenerate -m "describe the change"
```

## Frontend

In another terminal:

```sh
cd frontend
npm ci
npm run dev
```

Vite listens on [127.0.0.1:5173](http://127.0.0.1:5173) and proxies backend requests to port 8420. A production build is served by the backend.

```sh
npm test
npm run lint
npm run typecheck
npm run build
```

Use demo mode for fictional projects. Verify both languages in light/dark themes at desktop and mobile sizes. Keep visual changes scoped to the task; preserve brand tokens and reduced-motion behavior.

## Translations and hooks

Messages live in `frontend/src/i18n/pt-BR.json` and `en.json`. Use `t(key, parameters)` for visible text and accessibility descriptions. Both catalogs must have the same keys and interpolation parameters. New messages may use descriptive keys; migrated messages use stable `m…` identifiers. Never translate API/MCP identifiers or user content.

The syntax test rejects new fixed strings outside catalogs. `literais-tecnicos.json` documents existing protocol, CSS and storage literals; do not add interface messages to it. Constants containing labels use `mensagensDinamicas` to track language changes. Pass `idiomaAtual()` to `Intl` formatters.

Run POSIX hooks with `sh scripts/test-skyle-presenca.sh` from the repository root on Linux/macOS/WSL. Windows uses `scripts/test-skyle-presenca.ps1`. Tests install only into temporary directories and use synthetic loopback requests. See [hooks](hooks.md).

## API and contribution rules

`/api` routes require `Authorization: Bearer <token>`; `/health` is public. Interactive API documentation is at [127.0.0.1:8420/docs](http://127.0.0.1:8420/docs). UI localization leaves API schemas, MCP tool responses and export fields unchanged.

Keep the project portable: user paths, organizations and real project names belong in local configuration, never code, fixtures or examples. Local agent integrations (`.codex/`, `.ai-memory.toml`, `.mcp.json`, personal skills) stay out of git. Optional third-party integrations must stay optional.

Every behavior change needs a Keep a Changelog entry under `[Unreleased]` and relevant tests. Run focused tests first, the full suites at the end, plus lint/typecheck/build. AI agents working in this repository follow [AGENTS.md](../../../AGENTS.md).

## Personal-data verification

Copy `.skyle-termos-pessoais.example.json` to `.skyle-termos-pessoais.local.json` and replace examples with private terms to block. The real list is ignored by git and Docker. From the repository root:

```sh
python scripts/verificar-dados-pessoais.py
```

Missing/invalid lists or detected terms fail the check. Output shows file and line, not the sensitive term. It scans tracked and new non-ignored files. The official repository address (`REPOSITORIO_OFICIAL`) is allowed in any file. In CI, the list comes from the `SKYLE_TERMOS_PESSOAIS` repository secret (`--termos-env SKYLE_TERMOS_PESSOAIS`); pull requests from forks do not receive secrets, so the check runs again after merge.

## Licenses

Skyle is AGPL-3.0-or-later. Every code file starts with `SPDX-License-Identifier: AGPL-3.0-or-later`; `python scripts/verificar_spdx.py` checks it and `--corrigir` adds it where missing. After changing a backend or production frontend dependency, run `python scripts/licencas_terceiros.py --gerar` with the backend Python to rewrite `THIRD-PARTY-NOTICES.md`; without `--gerar`, the script (and `tests/test_licencas.py`) fails when a dependency shipped in the installer or image has no known license, a license outside the AGPL-compatible list, or is missing from the notices. The name and logo are not covered by the license (`TRADEMARKS.md`).
