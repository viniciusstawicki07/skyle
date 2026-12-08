# Hooks de presença: Windows, macOS e Linux

Português (Brasil) · [English](en/hooks.md)

Os hooks são opcionais e têm suporte para Claude Code, Codex e Antigravity. O Skyle continua funcionando pelo MCP sem eles. Use o script no computador em que o agente roda, não dentro do container do Skyle. Mantenha o checkout ou a cópia dos scripts num caminho estável.

## Windows

O script existente `scripts/skyle-presenca.ps1` permanece inalterado. No PowerShell, defina `SKYLE_TOKEN` no ambiente do usuário e reinicie os agentes. Para evitar gravar o segredo no histórico do terminal, obtenha o token pelo mecanismo de segredos de sua preferência; não o coloque em arquivos versionados.

```powershell
# Na raiz do checkout; instalador Windows existente, com backup e mesclagem.
.\scripts\instalar-hooks-presenca.ps1
# Apenas um agente: -Agente claude ou -Agente codex
# Antigravity: -Agente antigravity, ou -Agente todos para os três
# Conferir antes de gravar: -Simular
# Remover as entradas do Skyle: -Remover
powershell.exe -NoProfile -File scripts\test-skyle-presenca.ps1
```

O instalador Windows aplica imediatamente, salvo com `-Simular`, que só mostra o resultado. Os hooks Windows chamam PowerShell diretamente. Não use o formato antigo `cmd.exe /d /c`.

## macOS e Linux

Pré-requisitos no host: `/bin/sh`, `curl` e Python 3 para o instalador e os testes. O hook em si não usa Python. Defina `SKYLE_TOKEN` no ambiente herdado pelos agentes, com o mesmo token do Skyle. No terminal, uma forma de ler sem ecoar e sem colocar o valor no comando é:

```bash
read -r -s -p 'SKYLE_TOKEN: ' SKYLE_TOKEN; printf '\n'
export SKYLE_TOKEN
```

Execute esse trecho em bash (inclusive `bash` no macOS); para agentes abertos pela interface gráfica, configure o ambiente do seu iniciador de aplicativos. Um `export` em um terminal só vale para processos abertos a partir dele.

Na raiz do Skyle:

```sh
# Simula: não cria diretórios, arquivos nem backups.
sh scripts/instalar-hooks-presenca.sh
# Aplica, preservando configurações alheias e criando backups dos arquivos alterados.
sh scripts/instalar-hooks-presenca.sh --apply
# Seleção e remoção também simulam sem --apply.
sh scripts/instalar-hooks-presenca.sh --agent codex --apply
# Antigravity (ou --agent todos para os três):
sh scripts/instalar-hooks-presenca.sh --agent antigravity --apply
sh scripts/instalar-hooks-presenca.sh --remove --apply
```

`-Apply` é um alias de `--apply`. `--home /pasta/temporaria` permite inspecionar uma instalação isolada; não use um checkout como pasta global dos agentes. JSON inválido causa erro sem substituição dos arquivos. Repetir a instalação não duplica entradas. Os backups `.bak-<horário UTC>` ficam ao lado dos arquivos; somente arquivos alterados são gravados.

| Agente | Arquivo global | Eventos |
| --- | --- | --- |
| Claude Code | `~/.claude/settings.json` | `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Notification`, `Stop`, `SessionEnd` |
| Codex | `~/.codex/hooks.json` | `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Stop`, `Interrupt`, `SessionEnd` |
| Antigravity | `~/.gemini/config/hooks.json` | `SessionStart`, `PreToolUse`, `PostToolUse`, `Stop` |

Cada entrada POSIX chama `/bin/sh '<caminho>/scripts/skyle-presenca.sh' claude` ou `codex`, com timeout de 1 s. No Antigravity, a entrada fica no grupo `skyle-presenca` e leva o evento no fim (`antigravity PreToolUse`), com timeout de 5 s; o script responde em stdout o que o Antigravity pede (veja [Antigravity](agentes.md#antigravity-google)). O `--agent ambos`, padrão, continua sendo só Claude Code e Codex. O instalador faz o escape de caminhos com espaços e aspas. Arquivos de projeto, configurações MCP e integrações de outras ferramentas ficam preservados. Reinicie os agentes; no Codex, revise `/hooks` e confirme confiança se solicitado.

## Segurança e diagnóstico

O hook aceita só `claude|codex|antigravity`, valida o token como ASCII imprimível sem espaços e envia os bytes do stdin diretamente por `curl --data-binary @-`. A autorização é lida pelo curl na configuração do descritor 3 (/dev/fd/3), com aspas e barras escapadas; o token não aparece nos argumentos nem no ambiente herdado pelo curl. O descritor separado preserva o stdin como corpo. O stdin nunca vira código de shell. O destino é sempre `127.0.0.1`; proxies e `.curlrc` são ignorados. A conexão tem limite de 150 ms, e a operação completa, 800 ms. Falhas, token ausente e servidor desligado terminam silenciosamente com código 0. A única saída é a resposta fixa do Antigravity em stdout, escrita antes de qualquer envio.

`SKYLE_PRESENCA_PORTA` permite outra porta local (1–65535); o padrão é 8420. O token não vai para os arquivos de hooks. Sem sinais, confira o ambiente do processo do agente, a porta e o estado do Skyle. O status fica em **Configurações › Agentes** e no topo da sidebar; a presença expira após 120 s sem sinal.

## Testes no Linux, macOS e WSL

```sh
sh scripts/test-skyle-presenca.sh
```

No Windows com uma distribuição WSL instalada, abra o terminal dessa distribuição, entre no checkout (por exemplo, `/mnt/c/Projetos/Skyle`) e execute o mesmo comando. São necessários Python 3 e curl dentro da distribuição. A distribuição interna `docker-desktop` não substitui um ambiente WSL de desenvolvimento.

O harness usa um servidor loopback, dados sintéticos e diretórios temporários; não instala hooks reais. Verifica bytes, texto malicioso no stdin, tokens e portas inválidos, falhas silenciosas, caminhos especiais, mesclagem, simulação e backups. O GitHub Actions executa o mesmo harness em `ubuntu-latest` e `macos-latest`.
