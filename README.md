<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/marca/readme/banner-escuro.svg">
    <img src="docs/marca/readme/banner-claro.svg" alt="Skyle" width="100%">
  </picture>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-AGPL--3.0--or--later-2BB7A8?style=flat-square&labelColor=10202C" alt="AGPL-3.0-or-later license"></a>
  <img src="https://img.shields.io/badge/version-1.7.0-2BB7A8?style=flat-square&labelColor=10202C" alt="Version 1.7.0">
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-2BB7A8?style=flat-square&labelColor=10202C" alt="Windows, macOS and Linux">
  <img src="https://img.shields.io/badge/MCP-ready-2BB7A8?style=flat-square&labelColor=10202C" alt="MCP">
</p>

English · [Português (Brasil)](README.pt-BR.md)

Skyle is a local project board for people who work with AI coding agents. Each project is shown as an island on a map. Agents update cards through the Model Context Protocol (MCP), and Skyle reads versions, commits, tags, CHANGELOG files and usage records from your machine. It runs on `127.0.0.1`, without an account or telemetry.

## Trailer

<p align="center">
  <img src="docs/imagens/trailer-ilhas-en.gif" alt="Skyle home screen: project islands lighting up one by one" width="720">
</p>

The full trailer (58 s, with sound) is available as [MP4, landscape](https://github.com/viniciusstawicki07/skyle/releases/download/v1.7.0/skyle-trailer-en.mp4) and [MP4, vertical](https://github.com/viniciusstawicki07/skyle/releases/download/v1.7.0/skyle-trailer-en-vertical.mp4). It was made with the real interface in demo mode; its source is in [`video/`](video/).

## What it does

| Area | Description |
| --- | --- |
| Project map | Islands grow with milestone progress, look idle when a project stops and show a beacon when a bug is open |
| Kanban and bugs | Four columns, checklists, severity, reproduction steps and screenshots; only you complete a card |
| Review queue | Cards in testing from every project, with the agent's test steps, the CHANGELOG line and the linked commit |
| MCP agents | Claude Code and Codex are tested; other MCP clients can be registered by name |
| Live presence | Optional hooks show which agent is working, on which card and with which tool |
| Git and CHANGELOG | Local versions, tags, linked commits and CHANGELOG checks; mention `#12` in a commit to link card 12, or `SK-12` with a card prefix |
| Usage and time | Tokens by type, API-equivalent cost, model and tool time, waiting and breaks |
| Desktop app | Native window, tray icon, notifications and installers for Windows, macOS and Linux |
| Local backup | Scheduled packages, retention, restore and optional password encryption |
| Languages and themes | English and Brazilian Portuguese; light and dark themes; reduced motion is respected |

## Screens

The screenshots use fictional demo projects.

| Home | Kanban |
| --- | --- |
| ![Project map](docs/imagens/inicio-claro.png) | ![Cards and agent presence](docs/imagens/kanban-claro.png) |
| **Statistics summary** | **Detailed analysis** |
| ![Delivery, models and project effort](docs/imagens/estatisticas-resumo-claro.jpg) | ![Statistics tables and exports](docs/imagens/estatisticas-analise-claro.jpg) |

## Installation

**Desktop app (recommended).** Download the installer for your system from [Releases](https://github.com/viniciusstawicki07/skyle/releases): Windows (`.exe`, per-user install, no administrator rights), macOS (`.dmg`) or Linux (AppImage). Your data is stored in a separate folder and is kept when you update or uninstall. See the [desktop guide](docs/guia/en/desktop.md).

Each release includes `SHA256SUMS` so you can verify the download.

**Code signing.** Windows releases will use free code signing provided by [SignPath.io](https://signpath.io), certificate by [SignPath Foundation](https://signpath.org); the application is under review, and the policy is in [CODE_SIGNING.md](CODE_SIGNING.md). Until a release says it is signed, the system or an antivirus may warn on first launch.

**Docker.** On Windows, macOS or Linux:

1. Clone the repository and copy `.env.example` to `.env`. Set the folder that contains your projects and, optionally, a backup folder:

   ```dotenv
   SKYLE_PASTA_PROJETOS=/path/to/projects
   SKYLE_PASTA_BACKUP=/path/to/backups
   ```

2. Build and start:

   ```sh
   docker compose up -d --build
   ```

3. Read the access token with `docker compose logs skyle` and open `http://127.0.0.1:8420`.

To try Skyle without your own data, choose **Explore demo** on the token screen. For a native Python installation and other options, see [installation](docs/guia/en/instalacao.md).

## Connect an agent

Store the token in the `SKYLE_TOKEN` environment variable and add Skyle as an MCP server.

Claude Code:

```sh
claude mcp add --transport http --scope user skyle http://127.0.0.1:8420/mcp --header 'Authorization: Bearer ${SKYLE_TOKEN}'
```

Codex (`~/.codex/config.toml`):

```toml
[mcp_servers.skyle]
url = "http://127.0.0.1:8420/mcp"
bearer_token_env_var = "SKYLE_TOKEN"
```

The MCP tools are:

| Tool | Purpose |
| --- | --- |
| `skyle_start` | Start a card, or create one by title; returns the description, checklist and attachments |
| `skyle_passo` | Complete a checklist step |
| `skyle_done` | Send a card to testing with a summary, next step, CHANGELOG line and up to five test steps |
| `next_bug` | Take the open bug with the highest severity |
| `skyle_card` | Read a card without changing it |
| `skyle_anexo` | Read an attached screenshot |
| `add_card` | Create a card in To do |

Presence hooks are optional and available for Claude Code and Codex on Windows, macOS and Linux. See [agents](docs/guia/en/agentes.md) and [hooks](docs/guia/en/hooks.md).

## Testing with other agents

Skyle uses standard MCP over HTTP with a bearer token, so it should work with any MCP client that supports remote servers and custom headers. So far, only Claude Code and Codex have been tested end to end.

Reports from other agents are welcome, for example Cursor, Gemini CLI, OpenCode, Cline, Continue or Windsurf. If you try one, please open an issue with the **Agent test report** template and include:

- the agent and its version, and your operating system;
- how you configured the MCP server;
- which tools worked, and anything that failed or behaved differently.

A short report that something works is useful too. Confirmed agents will be listed in the [agents guide](docs/guia/en/agentes.md). Live presence and usage collection depend on each agent's hooks and log format, so they remain limited to Claude Code and Codex for now; contributions that add support for other agents are welcome.

## Privacy and security

- Everything runs locally: no account, cloud service or telemetry. The server listens only on `127.0.0.1`.
- The API, MCP and hooks require the token created on first start.
- Usage records keep numbers and metadata, never conversation content, command arguments or command output.
- Skyle reads git and CHANGELOG files, writes only the project setup files you approve and never commits.
- Backups exclude secrets by default; with a password, an encrypted package can include them.

See [privacy](docs/guia/en/privacidade.md) and [backup](docs/guia/en/backup.md). To report a vulnerability, follow [SECURITY.md](SECURITY.md).

## Contributing

Issues and pull requests are welcome: bug reports, ideas, documentation, translations and code. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request, and the [development guide](docs/guia/en/desenvolvimento.md) to run Skyle from source. Everyone taking part is expected to follow the [code of conduct](CODE_OF_CONDUCT.md).

More guides: [configuration](docs/guia/en/configuracao.md) · [statistics](docs/guia/en/estatisticas.md) · [brand](docs/marca/) · [roadmap](ROADMAP.md).

## License

Copyright © 2026 Vinicius Muller Stawicki.

Skyle is free software under the [GNU Affero General Public License, version 3 or later](LICENSE) (`AGPL-3.0-or-later`). You may use, study, change and share it. If you distribute a modified version, or let other people use it over a network, you must offer them its source code under the same license. Skyle shows the license and a link to its source code in Settings › About.

The name "Skyle" and its logo are not covered by the license; see [TRADEMARKS.md](TRADEMARKS.md). Licenses of bundled dependencies are listed in [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
