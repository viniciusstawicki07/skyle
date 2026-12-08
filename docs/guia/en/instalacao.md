# Installation

English · [Português (Brasil)](../instalacao.md)

Skyle runs on Windows, macOS and Linux. Docker is the recommended installation. The first part of the desktop version (native window and tray icon, built from source on Windows) is in the [desktop guide](desktop.md), with migration from Docker; installers are a later roadmap stage. Git must be available for project repository operations.

## With Docker

Install Docker Engine with Compose on Linux, or Docker Desktop on Windows/macOS. Clone the repository and copy `.env.example` to `.env` beside `docker-compose.yml`. Set your project root:

```dotenv
# Windows example: C:/Projects
# macOS example: /Users/you/Projects
# Linux example: /home/you/projects
SKYLE_PASTA_PROJETOS=/path/to/projects
SKYLE_PASTA_BACKUP=/path/to/backups
```

The project root is mounted at `/projetos` inside the container. Skyle converts between host and container paths and limits project browsing/writing to that root. `.env` is local and ignored by git.

```sh
docker compose up -d --build
curl --fail http://127.0.0.1:8420/health
docker compose logs skyle
```

In Windows PowerShell, use `curl.exe`. Read the token from the log and open [Skyle](http://127.0.0.1:8420). The token is stored in this browser, not in the repository. Use **Explore demo** for fictional data.

Compose publishes `127.0.0.1:8420:8420`; the server listens on all interfaces only inside the container. Do not remove the loopback restriction on the published port.

## Without Docker

Requirements: Python 3.12+, Node.js 24+ and Git. On macOS/Linux, from the checkout root:

```sh
cd backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
cd ../frontend
npm ci
npm run build
cd ..
export SKYLE_RAIZ_PROJETOS="$HOME/projects"
export SKYLE_DATA_DIR="$PWD/backend/data"
export SKYLE_STATIC_DIR="$PWD/frontend/dist"
cd backend
python -m uvicorn skyle.app:criar_app --factory --host 127.0.0.1 --port 8420
```

Create the project root before starting. On Windows PowerShell, activation is optional; invoke the virtual environment directly:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install ./backend
Push-Location frontend
npm ci
npm run build
Pop-Location
$env:SKYLE_RAIZ_PROJETOS = 'C:/Projects'
$env:SKYLE_DATA_DIR = "$PWD/backend/data"
$env:SKYLE_STATIC_DIR = "$PWD/frontend/dist"
backend/.venv/Scripts/python.exe -m uvicorn skyle.app:criar_app --factory --host 127.0.0.1 --port 8420
```

Migrations run at startup. Preserve the data directory when updating; it contains the database and attachments. See [backup](backup.md) before moving an installation.

## First access and language

Create a workspace, then add a local folder, new folder or repository-only project. Configure agents through [MCP](agentes.md). Presence hooks have a separate [cross-platform guide](hooks.md).

The interface detects supported browser languages; unsupported languages default to Portuguese. Choose **Settings › Appearance › Interface language** (in Portuguese, **Configurações › Aparência › Idioma da interface**) and save to override it. Theme and language are browser preferences, not server settings.

## Optional usage sources

Set the folders in `.env`, then recreate the container:

```dotenv
SKYLE_FONTE_CLAUDE=/path/to/.claude/projects
SKYLE_FONTE_CODEX=/path/to/.codex/sessions
# Optional, only when you use ai-memory:
SKYLE_FONTE_AI_MEMORY=/path/to/ai-memory/logs
```

Mount only these record directories, read-only. Never mount all of `.codex` or an ai-memory data directory: they may contain credentials or unrelated data. Without the variables, the sources are disabled. Claude Code and Codex support presence and usage collection; Antigravity supports presence only (see [Antigravity](agentes.md#antigravity-google)); additional registered agents support MCP authorship only.

Usage is collected incrementally without storing conversation text. ai-memory integration is independently optional globally and per project; follow the [original project](https://github.com/akitaonrails/ai-memory) for its installation.

## Stop, update and preserve data

```sh
docker compose stop
docker compose up -d --build
docker compose ps
```

The named `skyle-dados` volume persists across container rebuilds. Do not use `docker compose down -v` when preserving data. Keep a backup outside that volume; see [backup](backup.md).
