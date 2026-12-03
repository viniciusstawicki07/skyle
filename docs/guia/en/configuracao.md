# Configuration

English · [Português (Brasil)](../configuracao.md)

## Skyle settings

**Settings** contains Appearance, About, Workspaces, Agents, GitHub/GitLab integrations, Backup, Usage sources, Prices, Insight thresholds and Access token. Except for Appearance, sections share a save action; edits remain drafts until saved. The application warns before leaving with unsaved changes.

In **Appearance**, Theme and Language use matching cards and apply immediately. Use Tab to enter each radio group, arrow keys to choose, and Home/End for its first/last option. Choose System/Light/Dark and System/Português (Brasil)/English. The System card shows the detected language. Theme uses `skyle.tema`; language uses `skyle.idioma` in browser local storage. With System selected, language follows the browser's supported languages, falling back to pt-BR. Dates, numeric formats, prices and durations follow the chosen locale. API and MCP contracts keep their original names and formats.

Manage workspace names, colors and order in Workspaces. The sidebar shows agent connections near the top; click the block to open Agents. See [agents](agentes.md) and [hooks](hooks.md).

## Add a project and components

Choose an existing folder, create a folder or track a repository without a local folder. The mounted root bounds browsing and file creation. Review detected git remote, version manifest and CHANGELOG. A repository-only project has no kanban until promoted to a local project.

Each component can have a separate repository, manifest, CHANGELOG and commit history. The first component defines the island type. Removing a component removes its Skyle registration, not files on disk.

Project settings include WIP/card limits, optional ai-memory integration, version manifest, wiki and agent instruction template. Generic is the neutral template; Stawix Pipeline is optional. Changing the template does not rewrite existing files. Disabling ai-memory preserves history and requires no local ai-memory installation.

## CLI and commits

Run `skyle init --help` for options when registering a folder from the terminal. Set `SKYLE_TOKEN` and optionally `SKYLE_URL`. Review generated files; Skyle never commits. Mention `#<card>` in commit messages to link commits to cards. In a public repository, `#12` is GitHub issue or pull request 12: set **Card prefix** in the project settings (for example `SK`) and commits and the CHANGELOG cite `SK-12` instead; `#12` then no longer links, and `skyle_start` tells the agent which form to use. The CHANGELOG verifier compares format, versions, git tags and referenced cards; see the interface's Checks panel for the specific result.

## Usage and task time

Optional sources are imported incrementally every 60 seconds. Reimporting reads history again without duplicates. Claude usage comes from assistant message usage; Codex uses the new step's token usage, not session cumulative totals. Optional ai-memory logs count consolidation calls, with tokens unavailable when not recorded.

Usage is assigned by working folder and card activity intervals. Unregistered folders appear as outside projects; project usage outside a card interval appears as no card. Token types remain separate: new input, output (including reasoning), cache read and cache creation.

Prices are official API prices in USD per million tokens, with a source and retrieval date. An agent researches provider pages; Skyle does not fetch prices itself. Models without prices are excluded. API-equivalent cost is not the subscription bill.

Task time is divided into model thinking, tools, waiting for approval/questions/requests and breaks longer than 30 minutes. Breaks are excluded from active time. Tool metadata contains executable names, not command arguments. [Statistics](estatisticas.md) shows medians and independent sample sizes. Insight thresholds control server rules without calling AI.

## Environment variables

| Variable | Default / purpose |
| --- | --- |
| `SKYLE_DATA_DIR` | `./data`, `/data` in container; database and attachments |
| `SKYLE_STATIC_DIR` | `frontend/dist`, `/app/static` in container |
| `SKYLE_HOST`, `SKYLE_PORT` | `127.0.0.1`, `8420`; container binds internally to all interfaces, Compose publishes loopback only |
| `SKYLE_PORTA_PUBLICA` | Empty. In Docker, the host port that publishes Skyle when it is not 8420 (comma-separated). Skyle only accepts requests whose Host header is `127.0.0.1:<port>` or `localhost:<port>`, against DNS rebinding |
| `SKYLE_RAIZ_PROJETOS`, `SKYLE_RAIZ_HOST` | Mounted project root and equivalent host path |
| `SKYLE_INTERVALO_GIT` | Git scan interval, 60 seconds; 0 disables |
| `SKYLE_USO_CLAUDE`, `SKYLE_USO_CODEX`, `SKYLE_USO_AI_MEMORY` | Optional read-only source folders; absent means disabled |
| `SKYLE_INTERVALO_USO` | Usage collection interval, 60 seconds; 0 disables |
| `SKYLE_README` | README file served by the About link |
| `SKYLE_TOKEN` | Token for agents, hooks and CLI |
| `SKYLE_URL` | CLI server, default `http://127.0.0.1:8420` |
| `SKYLE_PRESENCA_PORTA` | Host hook port, default 8420 |
| `SKYLE_BACKUP_DIR`, `SKYLE_BACKUP_HOST` | Backup destination and display-only host path |
| `SKYLE_BACKUP_AUTOMATICO` | Automatic backup enabled by default; 0 disables |
| `SKYLE_SENHA_BACKUP` | Password for encrypted CLI restore |

Compose reads `SKYLE_PASTA_PROJETOS` (required), optional `SKYLE_PASTA_BACKUP` and `SKYLE_FONTE_*` from `.env`. Use `.env.example` as the neutral template. See [installation](instalacao.md) and [backup](backup.md).
