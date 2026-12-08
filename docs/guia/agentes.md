# Agentes

Português (Brasil) · [English](en/agentes.md)

Claude Code, Codex e Antigravity atualizam o Skyle pelo MCP, com chamadas curtas ao longo da tarefa. Outros clientes MCP também funcionam (veja [Outros agentes](#outros-agentes)).

- [Conectar Claude Code e Codex](#conectar-claude-code-e-codex)
- [Ferramentas MCP](#ferramentas-mcp)
- [Bloco do AGENTS.md](#bloco-do-agentsmd)
- [Presença ao vivo (hooks)](#presença-ao-vivo-hooks)
- [Antigravity (Google)](#antigravity-google)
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

**Configurações › Agentes › Conectar Claude Code, Codex e Antigravity** gera a configuração completa dos hooks para copiar. Cada evento chama um script local com timeout de um segundo; o script lê `SKYLE_TOKEN` do ambiente e envia o sinal só para `http://127.0.0.1:8420`. O corpo recebido pelo hook não é salvo.

| Cliente | Arquivo global | Eventos |
| --- | --- | --- |
| Claude Code | `~/.claude/settings.json` | `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Notification`, `Stop`, `SessionEnd` |
| Codex | `~/.codex/hooks.json` | `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Stop`, `Interrupt`, `SessionEnd` |
| Antigravity | `~/.gemini/config/hooks.json` | `SessionStart`, `PreToolUse`, `PostToolUse`, `Stop` (veja [Antigravity](#antigravity-google)) |

No Claude Code e no Codex, o `PreToolUse` não entra: cada evento custa uma partida do PowerShell (cerca de meio segundo) e o `PostToolUse` já traz a ferramenta e o arquivo.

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

## Antigravity (Google)

O Antigravity é um agente pronto do Skyle desde a fase 28: tem cor e iniciais próprias (AG), aparece na presença, nas faíscas da ilha, nos avatares e nas estatísticas. O que segue foi conferido na documentação oficial em dezembro de 2026 ([MCP](https://antigravity.google/docs/mcp), [hooks](https://antigravity.google/docs/hooks), [regras](https://antigravity.google/docs/rules) e [skills](https://antigravity.google/docs/skills)).

**1. MCP.** O arquivo global é `~/.gemini/config/mcp_config.json`, com servidores remotos em `serverUrl` e cabeçalhos em `headers`. **Configurações › Agentes › Conectar o Antigravity** traz o trecho pronto para copiar:

```json
{
  "mcpServers": {
    "skyle": {
      "serverUrl": "http://127.0.0.1:8420/mcp",
      "headers": { "Authorization": "Bearer <valor de SKYLE_TOKEN>" }
    }
  }
}
```

A documentação não prevê variável de ambiente nos cabeçalhos (`${SKYLE_TOKEN}` não aparece em nenhum exemplo), então troque o marcador pelo valor do token. Ele fica nesse arquivo global, fora dos projetos. Nunca use o `.agents/mcp_config.json` do projeto, que iria para o repositório. Se gerar um token novo, troque-o também nesse arquivo.

**2. Hooks de presença.** O arquivo global é `~/.gemini/config/hooks.json` (o `.agents/hooks.json` é do projeto e fica de fora). O formato agrupa os eventos sob um nome; o Skyle usa só o grupo `skyle-presenca` e preserva os outros. Eventos: `SessionStart`, `PreToolUse`, `PostToolUse` e `Stop`, com timeout de 5 s.

```powershell
.\scripts\instalar-hooks-presenca.ps1 -Agente antigravity -Simular
.\scripts\instalar-hooks-presenca.ps1 -Agente antigravity
```

No macOS e no Linux, `sh scripts/instalar-hooks-presenca.sh --agent antigravity` simula e `--apply` grava (veja o [guia de hooks](hooks.md)). O painel também gera o trecho para mesclar à mão.

O Antigravity lê a resposta do hook em stdout, e o `PreToolUse` e o `Stop` pedem o campo `decision`. O script responde sempre `{"decision":"allow"}` nesses dois eventos e `{}` nos outros, antes de qualquer envio: `allow` devolve a decisão à política padrão do Antigravity, sem aprovar nem bloquear nada. O evento vai como argumento na configuração; o stdin continua sendo só o corpo do POST. A documentação não diz o que acontece com saída vazia nem com código de saída diferente de zero, por isso o script nunca fica sem responder.

O corpo do hook traz `conversationId`, `cwd`, `workspacePaths`, `transcriptPath`, `modelName`, `lastUserInput`, `hookEventName` e, nos eventos de ferramenta, `toolCall` (`name` e `args`). O Skyle usa só o hash da conversa, o `cwd`, o evento, o nome da ferramenta e o nome-base do arquivo; o prompt, os argumentos e o caminho do transcrito não são guardados.

**3. Uso de tokens.** O Antigravity não tem fonte de uso no Skyle. O `transcript.jsonl` indicado em `transcriptPath` (em `~/.gemini/antigravity-cli`, `~/.gemini/antigravity-ide` ou `~/.gemini/antigravity`) não tem formato documentado. Relatos de terceiros indicam linhas com `input_tokens`, `cache_read_tokens`, `output_tokens` e `created_at`, mas sem o modelo nem a pasta de trabalho, que vêm só nos hooks. Sem isso, os tokens não se ligam a projetos e cards. Em **Configurações › Uso**, a fonte aparece como indisponível com essa explicação, e o Skyle mostra do Antigravity a presença e as chamadas do MCP. Não há preço cadastrado para os modelos dele.

**4. Instruções e skills.** O Antigravity lê `AGENTS.md` e `GEMINI.md` na pasta do workspace e nas pastas acima dela até a raiz do repositório (também em `.agents/`), além de `.agents/rules/*.md`; subpastas abaixo do workspace não são lidas. O bloco do Skyle no `AGENTS.md` funciona sem mudança. Skills ficam em `.agents/skills/<skill>/SKILL.md` (um nível só, com `description` no frontmatter) ou, para todos os projetos, em `~/.gemini/config/skills/`. As skills em `.claude/skills/` não são lidas.

## Outros agentes

Cadastre outros agentes pelo nome em Configurações › Agentes e use o identificador exibido nas chamadas MCP autenticadas. A presença por hooks fica com Claude Code, Codex e Antigravity, e a coleta de uso, com Claude Code e Codex.

## Integrações opcionais

- **[ai-memory](https://github.com/akitaonrails/ai-memory)**: memória de longo prazo das sessões. Se o projeto tem `.ai-memory.toml`, o Skyle mostra o link da wiki dele e pode contar as consolidações por LLM. Nada no Skyle depende dele.
- **Skill de pipeline**: o fluxo de trabalho sugerido para os agentes (veja [Bloco do AGENTS.md](#bloco-do-agentsmd)).


## Integrações opcionais e outros agentes

Em Configurações › Agentes, a opção global permite ou desliga ai-memory. Em Configurações de cada projeto, escolha se ele usa a integração. Sem ela não se exige marcador, aviso nem instalação. Marcadores detectados em instalações existentes continuam reconhecidos. A instalação e os comandos são documentados no [projeto original](https://github.com/akitaonrails/ai-memory).

Na mesma seção, cadastre outros agentes pelo nome. Use o identificador exibido em `agente="identificador"` nas ferramentas MCP (ou como nome exato do cliente MCP). O token de autenticação continua obrigatório. Claude Code, Codex e Antigravity já vêm prontos; a presença por hooks é deles, e a coleta de uso, só de Claude Code e Codex. Agentes adicionais têm autoria nos cards e eventos, sem métricas inferidas.
