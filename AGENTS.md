# Skyle: rules for AI agents

These rules apply to any AI agent (Claude Code, Codex and others) working in this repository. Human contributors should read [CONTRIBUTING.md](CONTRIBUTING.md).

## Before changing code

- Read only what the task needs: the relevant guide in `docs/guia/` (English in `docs/guia/en/`) and the code involved.
- Keep the change scoped to the task. Do not reorganize unrelated code.
- If something in the request seems wrong or risky, say so before changing it.

## Required

- **Never commit, push, tag, merge or open a pull request on your own.** When you finish, give the person the commands to run.
- **Update `CHANGELOG.md`** (Keep a Changelog, section `[Unreleased]`) for every code or behavior change.
- **Two languages:** interface text goes in both catalogs, `frontend/src/i18n/pt-BR.json` and `en.json`.
- **Reduced motion:** every animation respects `prefers-reduced-motion`.
- **Brand:** use the tokens in `docs/marca/` and the symbol `docs/marca/skyle-mark.svg`; do not invent colors or fonts.
- **Security:** the server listens only on `127.0.0.1`; the API and MCP require the token. No personal or third-party data in the repository.
- **Made for anyone:** paths, folders, personal tools, project names and organizations belong in configuration, never in code, tests, documentation or examples. Integrations with third-party tools stay optional.
- **Licenses:** new code files start with `SPDX-License-Identifier: AGPL-3.0-or-later`.

## Tests

- Run the tests and lint of what changed, then the full suites (see `docs/guia/en/desenvolvimento.md`).
- Desktop tests and measurements run only on a test copy: `SKYLE_DATA_DIR` in a temporary folder and `SKYLE_PORT` different from 8420. Never touch the person's installed Skyle or its data.
- Find processes and windows by the PID of the test copy, never by executable name or window title.
- Stress and example data come from versioned scripts in `scripts/`, with fictional names.

## When you finish

1. Run the tests and lint of what changed.
2. Update `CHANGELOG.md`.
3. Summarize in two or three lines what was done and the next step.
4. Give the commit commands, without running them.
