# Agents

English · [Português (Brasil)](../agentes.md)

Agents update Skyle through authenticated MCP calls. Claude Code, Codex and Antigravity are preconfigured identities. Other agents can be registered by name in **Settings › Agents**. Presence hooks are available for Claude Code, Codex and Antigravity, and usage collection only for Claude Code and Codex; the interface states this explicitly.

## Connect Claude Code and Codex

Put the token from your Skyle installation in `SKYLE_TOKEN`, in the environment inherited by each client. Do not save the token in the repository.

```sh
claude mcp add --transport http --scope user skyle http://127.0.0.1:8420/mcp --header 'Authorization: Bearer ${SKYLE_TOKEN}'
```

For Codex, merge into its global configuration:

```toml
[mcp_servers.skyle]
url = "http://127.0.0.1:8420/mcp"
bearer_token_env_var = "SKYLE_TOKEN"
```

Restart clients after changing environment variables. Preserve other MCP servers and project integrations. Interface language does not change tool names, parameters, returned text or API fields.

## MCP tools

| Tool | Parameters and behavior |
| --- | --- |
| `skyle_start` | `projeto`, optional `card` or `titulo`; starts/creates a card. Optional `passos` replaces the checklist, up to seven steps |
| `skyle_passo` | `projeto`, `card`, `n` (one-based); completes one step |
| `skyle_done` | `projeto`, `card`, `resumo`, `proximo`, optional `changelog` and `testar` (up to five short test steps shown under "How to test" in Review); moves to testing |
| `next_bug` | `projeto`; takes the highest-severity open bug |
| `skyle_card` | `projeto`, `card`; reads the full card without side effects |
| `skyle_anexo` | `projeto`, `card`, `n` (one-based); returns an attachment as an image |
| `add_card` | `projeto`, `titulo`, optional `tipo` (`feature`, `bug`, `tarefa`); creates a card in To do |

Pass `agente` when needed to identify a registered client. Resuming an existing card should omit `passos` to preserve its checklist. Agents deliver cards to testing; the person testing them completes the cards. No agent makes commits, pushes or tags through this workflow.

## AGENTS.md block

Project setup can generate a neutral Skyle block in `AGENTS.md`, a `CLAUDE.md` import and a Keep a Changelog file. The project slug identifies its MCP scope. Review generated files and copy the suggested git commands yourself.

Choose **Generic** or **Stawix Pipeline (optional)** in project settings. The template affects future generation and does not rewrite existing instruction files. Other pipeline templates can be added later. The optional Stawix skill adds SemVer and CHANGELOG workflow details; Skyle itself does not require that skill.

## Live presence

Follow [presence hooks on Windows, macOS, Linux and WSL](hooks.md). Global hooks are merged into `~/.claude/settings.json`, `~/.codex/hooks.json` and, for Antigravity, `~/.gemini/config/hooks.json`; project hooks remain untouched. stdin is transmitted as data, never executed.

Without hooks, MCP calls still provide agent status. Presence associates a card only when exactly one card is in progress for that agent; otherwise it describes project activity. Signals expire after 120 seconds without activity. This is an activity estimate, not CPU usage.

## Antigravity (Google)

Antigravity is a built-in Skyle agent since phase 28: it has its own color and initials (AG) and appears in presence, island sparks, avatars and statistics. The notes below were checked against the official documentation in December 2026 ([MCP](https://antigravity.google/docs/mcp), [hooks](https://antigravity.google/docs/hooks), [rules](https://antigravity.google/docs/rules) and [skills](https://antigravity.google/docs/skills)).

**1. MCP.** The global file is `~/.gemini/config/mcp_config.json`, with remote servers in `serverUrl` and headers in `headers`. **Settings › Agents › Connect Antigravity** has a snippet ready to copy:

```json
{
  "mcpServers": {
    "skyle": {
      "serverUrl": "http://127.0.0.1:8420/mcp",
      "headers": { "Authorization": "Bearer <SKYLE_TOKEN value>" }
    }
  }
}
```

The documentation does not support environment variables in headers (`${SKYLE_TOKEN}` appears in no example), so replace the placeholder with the token value. It stays in that global file, outside your projects. Never use the project's `.agents/mcp_config.json`, which would end up in the repository. If you generate a new token, update this file too.

**2. Presence hooks.** The global file is `~/.gemini/config/hooks.json` (`.agents/hooks.json` belongs to the project and is left alone). The format groups events under a name; Skyle only uses the `skyle-presenca` group and keeps the others. Events: `SessionStart`, `PreToolUse`, `PostToolUse` and `Stop`, with a 5 s timeout.

```powershell
.\scripts\instalar-hooks-presenca.ps1 -Agente antigravity -Simular
.\scripts\instalar-hooks-presenca.ps1 -Agente antigravity
```

On macOS and Linux, `sh scripts/instalar-hooks-presenca.sh --agent antigravity` previews and `--apply` writes (see the [hooks guide](hooks.md)). The settings panel also generates the snippet for manual merging.

Antigravity reads the hook response from stdout, and `PreToolUse` and `Stop` require a `decision` field. The script always answers `{"decision":"allow"}` for those two events and `{}` for the others, before sending anything: `allow` hands the decision back to Antigravity's default policy, approving or blocking nothing. The event is passed as an argument in the configuration; stdin remains only the POST body. The documentation does not say what happens with empty output or a non-zero exit code, so the script always answers.

The hook body carries `conversationId`, `cwd`, `workspacePaths`, `transcriptPath`, `modelName`, `lastUserInput`, `hookEventName` and, for tool events, `toolCall` (`name` and `args`). Skyle keeps only the conversation hash, `cwd`, the event, the tool name and the file base name; the prompt, arguments and transcript path are not stored.

**3. Token usage.** Antigravity has no usage source in Skyle. The `transcript.jsonl` named in `transcriptPath` (under `~/.gemini/antigravity-cli`, `~/.gemini/antigravity-ide` or `~/.gemini/antigravity`) has no documented format. Third-party reports describe lines with `input_tokens`, `cache_read_tokens`, `output_tokens` and `created_at`, but without the model or the working folder, which only the hooks carry. Without them, tokens cannot be linked to projects and cards. In **Settings › Usage**, the source shows as unavailable with that explanation, and Skyle shows Antigravity's presence and MCP calls. No prices are registered for its models.

**4. Instructions and skills.** Antigravity reads `AGENTS.md` and `GEMINI.md` in the workspace folder and each parent up to the repository root (also inside `.agents/`), plus `.agents/rules/*.md`; subfolders below the workspace are not read. Skyle's `AGENTS.md` block works unchanged. Skills live in `.agents/skills/<skill>/SKILL.md` (one level deep, with `description` in the frontmatter) or, for every project, in `~/.gemini/config/skills/`. Skills in `.claude/skills/` are not read.

## Other agents

Register an agent by name in **Settings › Agents** and use the displayed identifier as `agente="identifier"` in tool calls, or as the exact MCP client name. Authentication is always required. Registered agents receive authorship on cards and events, without inferred presence or usage metrics.

## Optional integrations

**ai-memory:** enable globally in **Settings › Agents**, then choose it per project. When disabled, no marker file, installation, warning or check is required. Existing detected markers remain recognized. Follow [ai-memory's original documentation](https://github.com/akitaonrails/ai-memory); Skyle does not require private infrastructure scripts.

**Pipeline:** choose the instruction template appropriate to your project. Neither the optional ai-memory integration nor a pipeline skill is needed to use the board or MCP.
