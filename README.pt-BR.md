<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/marca/readme/banner-escuro.svg">
    <img src="docs/marca/readme/banner-claro.svg" alt="Skyle" width="100%">
  </picture>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-AGPL--3.0--or--later-2BB7A8?style=flat-square&labelColor=10202C" alt="Licença AGPL-3.0-or-later"></a>
  <img src="https://img.shields.io/badge/vers%C3%A3o-1.7.0-2BB7A8?style=flat-square&labelColor=10202C" alt="Versão 1.7.0">
  <img src="https://img.shields.io/badge/Windows%20%C2%B7%20macOS%20%C2%B7%20Linux-2BB7A8?style=flat-square&labelColor=10202C" alt="Windows, macOS e Linux">
  <img src="https://img.shields.io/badge/MCP-pronto-2BB7A8?style=flat-square&labelColor=10202C" alt="MCP">
</p>

[English](README.md) · Português (Brasil)

O Skyle é um painel local de projetos para quem trabalha com agentes de IA. Cada projeto aparece como uma ilha num mapa. Os agentes atualizam os cards pelo Model Context Protocol (MCP), e o Skyle lê versões, commits, tags, CHANGELOGs e registros de uso no seu computador. Ele roda em `127.0.0.1`, sem conta e sem telemetria.

## Trailer

<p align="center">
  <img src="docs/imagens/trailer-ilhas-pt.gif" alt="Tela Início do Skyle: as ilhas dos projetos acendem uma a uma" width="720">
</p>

O trailer completo (58 s, com som) está em [MP4, horizontal](https://github.com/viniciusstawicki07/skyle/releases/download/v1.7.0/skyle-trailer-pt.mp4) e [MP4, vertical](https://github.com/viniciusstawicki07/skyle/releases/download/v1.7.0/skyle-trailer-pt-vertical.mp4). Ele foi feito com a interface real no modo demonstração, e o código está em [`video/`](video/).

## O que ele faz

| Área | Descrição |
| --- | --- |
| Mapa de projetos | As ilhas crescem com o progresso do marco, ficam paradas quando o projeto para e acendem um farol quando há bug aberto |
| Kanban e bugs | Quatro colunas, checklists, severidade, passos para reproduzir e capturas de tela; só você conclui um card |
| Fila de revisão | Os cards em testes de todos os projetos, com os passos de teste do agente, a linha do CHANGELOG e o commit ligado |
| Agentes MCP | Claude Code e Codex foram testados; outros clientes MCP podem ser registrados pelo nome |
| Presença ao vivo | Hooks opcionais mostram qual agente está trabalhando, em qual card e com qual ferramenta |
| Git e CHANGELOG | Versões, tags e commits locais e verificação do CHANGELOG; cite `#12` num commit para ligá-lo ao card 12, ou `SK-12` com prefixo dos cards |
| Uso e tempo | Tokens por tipo, custo equivalente em API, tempo de modelo e de ferramentas, espera e pausas |
| App desktop | Janela nativa, ícone na bandeja, avisos e instaladores para Windows, macOS e Linux |
| Backup local | Pacotes agendados, retenção, restauração e criptografia opcional com senha |
| Idiomas e temas | Português do Brasil e inglês; temas claro e escuro; respeita a preferência de reduzir movimento |

## Telas

As capturas usam projetos fictícios do modo demonstração.

| Início | Kanban |
| --- | --- |
| ![Mapa de projetos](docs/imagens/inicio-claro.png) | ![Cards e presença dos agentes](docs/imagens/kanban-claro.png) |
| **Resumo das estatísticas** | **Análise detalhada** |
| ![Entregas, modelos e esforço por projeto](docs/imagens/estatisticas-resumo-claro.jpg) | ![Tabelas e exportações das estatísticas](docs/imagens/estatisticas-analise-claro.jpg) |

## Instalação

**App desktop (recomendado).** Baixe o instalador do seu sistema em [Releases](https://github.com/viniciusstawicki07/skyle/releases): Windows (`.exe`, instalação por usuário, sem administrador), macOS (`.dmg`) ou Linux (AppImage). Os dados ficam numa pasta separada e são mantidos ao atualizar ou desinstalar. Veja o [guia do desktop](docs/guia/desktop.md).

Cada release traz o `SHA256SUMS` para você conferir o download.

**Assinatura de código.** As versões para Windows vão usar a assinatura de código gratuita fornecida pela [SignPath.io](https://signpath.io), com certificado da [SignPath Foundation](https://signpath.org); o pedido está em análise, e a política está no [CODE_SIGNING.md](CODE_SIGNING.md). Enquanto uma release não disser que está assinada, o sistema ou um antivírus pode avisar na primeira abertura.

**Docker.** No Windows, no macOS ou no Linux:

1. Clone o repositório e copie `.env.example` para `.env`. Informe a pasta que contém seus projetos e, se quiser, uma pasta de backup:

   ```dotenv
   SKYLE_PASTA_PROJETOS=/caminho/dos/projetos
   SKYLE_PASTA_BACKUP=/caminho/dos/backups
   ```

2. Construa e inicie:

   ```sh
   docker compose up -d --build
   ```

3. Leia o token de acesso com `docker compose logs skyle` e abra `http://127.0.0.1:8420`.

Para experimentar sem os seus dados, escolha **Explorar demonstração** na tela do token. Para a instalação nativa com Python e outras opções, veja a [instalação](docs/guia/instalacao.md).

## Conectar um agente

Guarde o token na variável de ambiente `SKYLE_TOKEN` e adicione o Skyle como servidor MCP.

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

As ferramentas MCP são:

| Ferramenta | Para que serve |
| --- | --- |
| `skyle_start` | Inicia um card, ou cria um pelo título; devolve descrição, checklist e anexos |
| `skyle_passo` | Conclui um passo da checklist |
| `skyle_done` | Manda o card para testes com resumo, próximo passo, linha do CHANGELOG e até cinco passos de teste |
| `next_bug` | Pega o bug aberto de maior severidade |
| `skyle_card` | Lê um card sem alterá-lo |
| `skyle_anexo` | Lê uma captura de tela anexada |
| `add_card` | Cria um card em A fazer |

Os hooks de presença são opcionais e existem para Claude Code e Codex no Windows, no macOS e no Linux. Veja [agentes](docs/guia/agentes.md) e [hooks](docs/guia/hooks.md).

## Testes com outros agentes

O Skyle usa MCP padrão por HTTP, com token no cabeçalho, então deve funcionar com qualquer cliente MCP que aceite servidores remotos e cabeçalhos personalizados. Até agora, só o Claude Code e o Codex foram testados de ponta a ponta.

Relatos com outros agentes são bem-vindos, por exemplo Cursor, Gemini CLI, OpenCode, Cline, Continue ou Windsurf. Se você testar um deles, abra uma issue com o modelo **Relato de teste com agente** e informe:

- o agente, a versão dele e o seu sistema operacional;
- como você configurou o servidor MCP;
- quais ferramentas funcionaram e o que falhou ou se comportou de outro jeito.

Um relato curto dizendo que funciona também ajuda. Os agentes confirmados entram no [guia de agentes](docs/guia/agentes.md). A presença ao vivo e a coleta de uso dependem dos hooks e do formato de registro de cada agente, por isso continuam restritas ao Claude Code e ao Codex por enquanto. Contribuições que tragam suporte a outros agentes são bem-vindas.

## Privacidade e segurança

- Tudo roda localmente: sem conta, sem serviço na nuvem e sem telemetria. O servidor escuta só em `127.0.0.1`.
- A API, o MCP e os hooks exigem o token criado na primeira inicialização.
- Os registros de uso guardam números e metadados, nunca o conteúdo das conversas, argumentos ou saídas de comandos.
- O Skyle lê git e CHANGELOG, escreve só os arquivos de configuração de projeto que você aprova e nunca faz commit.
- O backup deixa os segredos de fora por padrão; com senha, um pacote criptografado pode incluí-los.

Veja [privacidade](docs/guia/privacidade.md) e [backup](docs/guia/backup.md). Para relatar uma vulnerabilidade, siga o [SECURITY.md](SECURITY.md).

## Como contribuir

Issues e pull requests são bem-vindos: relatos de bug, ideias, documentação, traduções e código. Leia o [CONTRIBUTING.md](CONTRIBUTING.md) antes de abrir um pull request, e o [guia de desenvolvimento](docs/guia/desenvolvimento.md) para rodar o Skyle a partir do código. Quem participa segue o [código de conduta](CODE_OF_CONDUCT.md).

Mais guias: [configuração](docs/guia/configuracao.md) · [estatísticas](docs/guia/estatisticas.md) · [marca](docs/marca/) · [roteiro](ROADMAP.md).

## Licença

Copyright © 2026 Vinicius Muller Stawicki.

O Skyle é software livre, sob a [GNU Affero General Public License, versão 3 ou posterior](LICENSE) (`AGPL-3.0-or-later`). Você pode usar, estudar, alterar e compartilhar. Se distribuir uma versão modificada, ou deixar outras pessoas usarem pela rede, precisa oferecer o código-fonte dela sob a mesma licença. O Skyle mostra a licença e o link do código-fonte em Configurações › Sobre.

O nome "Skyle" e a logo não estão cobertos pela licença; veja o [TRADEMARKS.md](TRADEMARKS.md). As licenças das dependências incluídas estão no [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).
