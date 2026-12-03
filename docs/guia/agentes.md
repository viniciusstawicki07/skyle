# Agentes

Português (Brasil) · [English](en/agentes.md)

Claude Code e Codex atualizam o Skyle pelo MCP, com chamadas curtas ao longo da tarefa. Outros clientes MCP também funcionam (veja [Outros agentes](#outros-agentes)).

- [Conectar Claude Code e Codex](#conectar-claude-code-e-codex)
- [Ferramentas MCP](#ferramentas-mcp)
- [Bloco do AGENTS.md](#bloco-do-agentsmd)
- [Presença ao vivo (hooks)](#presença-ao-vivo-hooks)
- [Outros agentes](#outros-agentes)
- [Integrações opcionais](#integrações-opcionais)

## Conectar Claude Code e Codex

Os dois usam o mesmo endpoint, `http://127.0.0.1:8420/mcp`, com o token da API no cabeçalho `Authorization: Bearer`. Para o token não ficar escrito em nenhum arquivo, guarde-o numa variável de ambiente do seu usuário e faça os clientes lerem dela.

**1. Guarde o token numa variável de ambiente.**

macOS e Linux: acrescente ao `~/.zshrc` ou `~/.bashrc` e abra um terminal novo.

```bash
export SKYLE_TOKEN="cole-o-token-aqui"
```

Windows (PowerShell), para o seu usuário; feche e abra o terminal depois:

```powershell
[Environment]::SetEnvironmentVariable("SKYLE_TOKEN", "cole-o-token-aqui", "User")
```

Use um nome próprio como `SKYLE_TOKEN`: o Claude Code deixa vazios, de propósito, nomes de credenciais conhecidas como `ANTHROPIC_API_KEY` ou `NPM_TOKEN`.

**2. Claude Code.** Adicione no escopo `user` (fica na sua configuração de usuário, fora de qualquer repositório). As aspas simples mantêm o `${SKYLE_TOKEN}` literal; o Claude Code expande a variável ao conectar:

```bash
claude mcp add --transport http --scope user skyle http://127.0.0.1:8420/mcp --header 'Authorization: Bearer ${SKYLE_TOKEN}'
```

Confira com `claude mcp list` (deve aparecer `✔ Connected`) ou, dentro de uma sessão, com `/mcp`.

**3. Codex.** No `~/.codex/config.toml` do seu usuário, o Codex lê o token da variável indicada em `bearer_token_env_var`:

```toml
[mcp_servers.skyle]
url = "http://127.0.0.1:8420/mcp"
bearer_token_env_var = "SKYLE_TOKEN"
```

Confira com `codex mcp list` ou, dentro do Codex, com `/mcp`.

**Configurações › Agentes** mostra o último sinal de cada agente pelo MCP e pelos hooks, para você saber se a conexão está de pé.

## Ferramentas MCP

As definições e as respostas são curtas, porque entram no contexto de toda sessão. Fechar uma tarefa custa uma chamada e algumas dezenas de tokens.

| Ferramenta | Efeito | Resposta |
| --- | --- | --- |
| `skyle_start(projeto, card?, titulo?, passos?, componente?)` | Move o card para "Em andamento" ou cria pelo título; `passos` (até 7 frases) inicia ou substitui a checklist, e omiti-lo preserva a atual | Pelo título: `ok #33`. Card existente: `ok #33 · tipo · título`, a descrição (até 1.500 caracteres, com `… (continua: skyle_card)` se cortar), a checklist e `anexos: N (skyle_anexo)` |
| `skyle_passo(projeto, card, n)` | Conclui o passo `n` da checklist (começa em 1) | `ok #33 2/4` |
| `skyle_done(projeto, card, resumo, proximo, changelog?, componente?, testar?)` | Move para "Em testes", grava "Onde parei", a linha do CHANGELOG e, em `testar`, até 5 passos curtos de teste que a tela Revisar mostra em "Como testar" (sem eles, a tela mostra só o resumo) | `ok #24` ou `ok #24 · sem entrada no CHANGELOG` |
| `next_bug(projeto)` | Pega o bug em "A fazer" mais grave (empate: o mais antigo) | `#22 alta · título`, até 2 linhas de passos, de esperado e de obtido, e `anexos: N (skyle_anexo)`, ou vazio |
| `skyle_card(projeto, card)` | Só leitura: tipo, coluna, marco, componente, motivo da última reabertura, descrição inteira, campos do bug, checklist, "como testar" e anexos | Texto simples, uma informação por linha |
| `skyle_anexo(projeto, card, n)` | Só leitura: o anexo `n` (começa em 1) como imagem do MCP, reduzida para no máximo 1568 px de lado e 3,75 MB | Imagem, ou erro em uma linha |
| `add_card(projeto, titulo, tipo?)` | Cria em "A fazer" (`feature`, `bug` ou `tarefa`) | `ok #34` |

Ler um card não gera evento no histórico; o agente não precisa abrir a interface nem a API. Erros vêm em uma linha, como `erro: card #99 não existe`. Nenhuma ferramenta conclui card: mover para "Concluído" é só pela interface. Os agentes também nunca fazem commit; eles atualizam o CHANGELOG e geram os comandos para você.

## Bloco do AGENTS.md

O projeto de cada repositório vem de um bloco no `AGENTS.md`, gravado pelo cadastro (ou pelo `skyle init`) entre `<!-- skyle:start -->` e `<!-- skyle:end -->`. O `CLAUDE.md` só importa o `AGENTS.md` (`@AGENTS.md`), para Claude Code e Codex seguirem a mesma regra. A ideia do bloco é esta:

```markdown
## Skyle (projeto: meu-projeto)
- Ao começar uma tarefa: chame skyle_start (com os passos, se o plano tiver mais de duas etapas).
- Ao concluir cada etapa: chame skyle_passo.
- Ao terminar: atualize o CHANGELOG e chame skyle_done(card, resumo em 1 frase, próximo passo em 1 frase, linha do CHANGELOG, testar com até 5 passos curtos para conferir). Não leia o kanban antes.
- Nunca faça commit, push ou tag; gere os comandos com "#<card>" na mensagem.
- "Corrija os bugs": chame next_bug() e repita até retornar vazio.
```

O repositório traz também uma skill de pipeline opcional (`.agents/skills/stawix-pipeline/`), que detalha esse fluxo com SemVer e Keep a Changelog. O bloco padrão é genérico. Em Configurações do projeto, escolha Genérico ou Stawix Pipeline; a escolha é usada nas próximas gravações, sem reescrever arquivos existentes. Projetos que já usavam Stawix mantêm o modelo.

## Presença ao vivo (hooks)

Com os hooks ligados, o Skyle mostra no card o que cada agente está fazendo agora (ferramenta e nome do arquivo) e mede o tempo das tarefas com mais precisão. Sem hooks, o status vem só das chamadas MCP.

**Configurações › Agentes › Conectar Claude Code e Codex** gera a configuração completa dos hooks para copiar. Cada evento chama um script local com timeout de um segundo; o script lê `SKYLE_TOKEN` do ambiente e envia o sinal só para `http://127.0.0.1:8420`. O corpo recebido pelo hook não é salvo.

| Cliente | Arquivo global | Eventos |
| --- | --- | --- |
| Claude Code | `~/.claude/settings.json` | `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Notification`, `Stop`, `SessionEnd` |
| Codex | `~/.codex/hooks.json` | `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Stop`, `Interrupt`, `SessionEnd` |

O `PreToolUse` não entra: cada evento custa uma partida do PowerShell (cerca de meio segundo) e o `PostToolUse` já traz a ferramenta e o arquivo.

**Windows.** O script é `scripts/skyle-presenca.ps1`, chamado pelo Windows PowerShell sem nenhum shell no meio. O jeito mais simples é rodar, no PowerShell e na pasta do Skyle, `.\scripts\instalar-hooks-presenca.ps1`: ele mescla os hooks nos dois arquivos acima, faz cópia de segurança, não duplica se rodar de novo e remove as entradas antigas com `cmd.exe` (`-Remover` desfaz). Para fazer à mão, mescle o objeto gerado pelo painel no arquivo global, preservando o que já existe. As entradas têm esta forma, com o caminho real do repositório.

No Claude Code, o comando e os argumentos ficam separados (`args`), e o Claude Code executa o PowerShell direto, sem bash:

```json
{ "hooks": [{ "type": "command", "command": "powershell.exe", "args": ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", "<pasta-do-skyle>\\scripts\\skyle-presenca.ps1", "claude"], "timeout": 1 }] }
```

No Codex, a linha é texto e funciona igual se ele usar bash, cmd ou PowerShell. O caminho vai com barras normais:

```json
{ "hooks": [{ "type": "command", "command": "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"C:/<pasta-do-skyle>/scripts/skyle-presenca.ps1\" codex", "commandWindows": "<a mesma linha>", "timeout": 1 }] }
```

O caminho precisa começar com a letra da unidade e não pode ter `"`, `%`, `&`, `|`, `<`, `>`, `^`, `!`, `$` nem `` ` ``. Não use o formato antigo `cmd.exe /d /c "..."`: no Windows o Claude Code roda comandos de texto pelo Git Bash, que transforma `/d` e `/c` em caminhos; o cmd então abre em modo interativo e executa como comandos o texto da conversa recebido no stdin. Para conferir a sua instalação, rode `powershell -File scripts\test-skyle-presenca.ps1`.

**macOS e Linux.** Use o hook POSIX e o instalador com simulação e aplicação explícita. O [guia de hooks](hooks.md) traz a instalação nos três sistemas e os testes no WSL.

Depois de mesclar a configuração no Codex, abra `/hooks` nele e confirme a confiança na definição local. Consulte também as referências oficiais de [hooks do Claude Code](https://code.claude.com/docs/en/hooks) e [hooks do Codex](https://learn.chatgpt.com/docs/hooks).

A presença é temporária: o card é associado só quando há um único card em andamento para aquele agente, e o agente aparece como parado quando o sinal expira (120 s sem atividade).

## Outros agentes

Cadastre outros agentes pelo nome em Configurações › Agentes e use o identificador exibido nas chamadas MCP autenticadas. Presença e coleta de uso continuam exclusivas de Claude Code e Codex.

## Integrações opcionais

- **[ai-memory](https://github.com/akitaonrails/ai-memory)**: memória de longo prazo das sessões. Se o projeto tem `.ai-memory.toml`, o Skyle mostra o link da wiki dele e pode contar as consolidações por LLM. Nada no Skyle depende dele.
- **Skill de pipeline**: o fluxo de trabalho sugerido para os agentes (veja [Bloco do AGENTS.md](#bloco-do-agentsmd)).


## Integrações opcionais e outros agentes

Em Configurações › Agentes, a opção global permite ou desliga ai-memory. Em Configurações de cada projeto, escolha se ele usa a integração. Sem ela não se exige marcador, aviso nem instalação. Marcadores detectados em instalações existentes continuam reconhecidos. A instalação e os comandos são documentados no [projeto original](https://github.com/akitaonrails/ai-memory).

Na mesma seção, cadastre outros agentes pelo nome. Use o identificador exibido em `agente="identificador"` nas ferramentas MCP (ou como nome exato do cliente MCP). O token de autenticação continua obrigatório. Claude Code e Codex já vêm prontos; presença por hooks e coleta de uso continuam exclusivas deles. Agentes adicionais têm autoria nos cards e eventos, sem métricas inferidas.
