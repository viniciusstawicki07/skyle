# Agents

English · [Português (Brasil)](../agentes.md)

Agents update Skyle through authenticated MCP calls. Claude Code and Codex are preconfigured identities. Other agents can be registered by name in **Settings › Agents**. Presence hooks and usage collection remain limited to Claude Code and Codex; the interface states this explicitly.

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

Follow [presence hooks on Windows, macOS, Linux and WSL](hooks.md). Global hooks are merged into `~/.claude/settings.json` and `~/.codex/hooks.json`; project hooks remain untouched. stdin is transmitted as data, never executed.

Without hooks, MCP calls still provide agent status. Presence associates a card only when exactly one card is in progress for that agent; otherwise it describes project activity. Signals expire after 120 seconds without activity. This is an activity estimate, not CPU usage.

## Other agents

Register an agent by name in **Settings › Agents** and use the displayed identifier as `agente="identifier"` in tool calls, or as the exact MCP client name. Authentication is always required. Registered agents receive authorship on cards and events, without inferred presence or usage metrics.

## Optional integrations

**ai-memory:** enable globally in **Settings › Agents**, then choose it per project. When disabled, no marker file, installation, warning or check is required. Existing detected markers remain recognized. Follow [ai-memory's original documentation](https://github.com/akitaonrails/ai-memory); Skyle does not require private infrastructure scripts.

**Pipeline:** choose the instruction template appropriate to your project. Neither the optional ai-memory integration nor a pipeline skill is needed to use the board or MCP.
