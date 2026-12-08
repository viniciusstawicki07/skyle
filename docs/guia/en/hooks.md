# Presence hooks: Windows, macOS and Linux

English · [Português (Brasil)](../hooks.md)

Hooks are optional and support Claude Code, Codex and Antigravity. Skyle also works through MCP without them. Run the scripts on the agent's host, outside the Skyle container, and keep their checkout location stable.

## Windows

The existing `scripts/skyle-presenca.ps1` is unchanged. Set `SKYLE_TOKEN` in the environment inherited by your agents, then restart them. Keep secrets out of versioned files and terminal history.

```powershell
.\scripts\instalar-hooks-presenca.ps1
# Only one agent: -Agente claude or -Agente codex
# Antigravity: -Agente antigravity, or -Agente todos for all three
# Preview without writing: -Simular
# Remove Skyle hooks: -Remover
powershell.exe -NoProfile -File scripts\test-skyle-presenca.ps1
```

The Windows installer applies immediately, merging configurations and creating backups, unless you pass `-Simular`, which only shows the result. Windows hooks invoke PowerShell directly; do not use the old `cmd.exe /d /c` format.

## macOS and Linux

The host needs `/bin/sh`, curl and Python 3 for installation/tests. The hook itself does not need Python. Set `SKYLE_TOKEN` to your Skyle token in the agent's environment. From bash, you can read it without echoing or putting the secret in the command:

```bash
read -r -s -p 'SKYLE_TOKEN: ' SKYLE_TOKEN; printf '\n'
export SKYLE_TOKEN
```

Use bash for this snippet, including on macOS. Agents launched from a graphical launcher need the variable in that launcher's environment; an export in a terminal affects only its child processes.

From the checkout root:

```sh
sh scripts/instalar-hooks-presenca.sh                     # dry run, no writes
sh scripts/instalar-hooks-presenca.sh --apply             # merge and back up
sh scripts/instalar-hooks-presenca.sh --agent codex --apply
sh scripts/instalar-hooks-presenca.sh --agent antigravity --apply   # or --agent todos
sh scripts/instalar-hooks-presenca.sh --remove --apply
```

`-Apply` aliases `--apply`. `--home /temporary/folder` supports isolated inspection and tests. Invalid JSON fails without replacing files. Repeated installation does not duplicate hooks. Changed files receive adjacent `.bak-<UTC timestamp>` backups; unchanged files are not rewritten. Project files, MCP settings and other tools' integrations are preserved.

| Agent | Global file | Events |
| --- | --- | --- |
| Claude Code | `~/.claude/settings.json` | `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Notification`, `Stop`, `SessionEnd` |
| Codex | `~/.codex/hooks.json` | `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Stop`, `Interrupt`, `SessionEnd` |
| Antigravity | `~/.gemini/config/hooks.json` | `SessionStart`, `PreToolUse`, `PostToolUse`, `Stop` |

Entries invoke `/bin/sh '<path>/scripts/skyle-presenca.sh' claude` or `codex` with a one-second hook timeout. For Antigravity, entries live in the `skyle-presenca` group and end with the event (`antigravity PreToolUse`), with a five-second timeout; the script answers on stdout what Antigravity expects (see [Antigravity](agentes.md#antigravity-google)). The default `--agent ambos` still means Claude Code and Codex only. Paths containing spaces and quotes are escaped. Restart agents after installation; in Codex, review `/hooks` and trust the local definition if asked.

## Security and troubleshooting

Only `claude|codex|antigravity` are accepted. The token must contain printable ASCII without spaces. stdin bytes go directly to `curl --data-binary @-` and are never evaluated as shell code. Authorization is read from curl configuration on descriptor 3 (/dev/fd/3), with quotes and backslashes escaped. The token is absent from curl arguments and its inherited environment; the separate descriptor preserves stdin as the body. The destination is always loopback; proxies and `.curlrc` are disabled. Connection timeout is 150 ms, total request timeout 800 ms. The hook always exits silently with code 0, including for missing tokens and unavailable servers. The only output is Antigravity's fixed stdout response, written before anything is sent.

`SKYLE_PRESENCA_PORTA` selects a different local port from 1–65535 (default 8420). Tokens are never written into hook configurations. For missing signals, check the agent process's environment, the port and Skyle's health. View status in **Settings › Agents** or at the top of the sidebar. Presence expires after 120 seconds without a signal.

## Linux, macOS and WSL tests

```sh
sh scripts/test-skyle-presenca.sh
```

For WSL, open an installed development distribution, enter the checkout (for example `/mnt/c/Projects/Skyle`) and run the same command. Install Python 3 and curl in that distribution. The internal `docker-desktop` distribution is not a development distribution.

Tests use loopback HTTP, synthetic payloads and temporary directories. They never install real hooks. They cover binary transport, malicious stdin, token/port validation, silent failures, special paths, merging, dry runs and backups. GitHub Actions runs this harness on `ubuntu-latest` and `macos-latest`.
