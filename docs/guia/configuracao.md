# Configuração

Português (Brasil) · [English](en/configuracao.md)

Como cadastrar projetos, ajustar o Skyle e entender o que ele confere sozinho.

- [Configurações do Skyle](#configurações-do-skyle)
- [Adicionar projeto](#adicionar-projeto)
- [Projeto multirepo](#projeto-multirepo)
- [CLI `skyle init`](#cli-skyle-init)
- [Commits](#commits)
- [Verificação do CHANGELOG](#verificação-do-changelog)
- [Estatísticas de uso](#estatísticas-de-uso)
- [Tempo das tarefas](#tempo-das-tarefas)
- [Variáveis de ambiente](#variáveis-de-ambiente)

## Configurações do Skyle

Em **Aparência**, Tema e Idioma têm cartões com aplicação imediata e preferência guardada neste navegador. Use Tab para entrar no grupo e as setas para escolher; Home e End vão às extremidades. O idioma pode ser Sistema (navegador), Português (Brasil) ou English. O cartão Sistema mostra o idioma detectado; idiomas não suportados usam pt-BR. Datas, números, moedas e durações seguem o idioma escolhido. API, respostas MCP e campos das exportações preservam seus formatos.

A entrada **Configurações** da barra lateral (`/configuracoes`) abre **Aparência**. A navegação organiza as páginas por grupo; cada seção tem uma rota própria:

| Seção | O que tem |
| --- | --- |
| Geral | **Aparência** (`/configuracoes/aparencia`): tema Sistema, Claro ou Escuro, salvo neste navegador; **Sobre** (`/configuracoes/sobre`): versão, pastas, banco e README |
| Workspaces | **Workspaces** (`/configuracoes/workspaces`): criar, renomear, trocar a cor e reordenar (a ordem é a das abas da página inicial) |
| Agentes | **Agentes** (`/configuracoes/agentes`): conexão de Claude Code, Codex e Antigravity (com o trecho do MCP do Antigravity) e configuração dos hooks de presença |
| Integrações | **GitHub** (`/configuracoes/github`) e **GitLab** (`/configuracoes/gitlab`): credenciais de leitura para [Commits](#commits). `/configuracoes/integracoes` continua como atalho para GitHub |
| Dados | **Backup** (`/configuracoes/backup`): pacotes e cópias locais antigas (veja [backup.md](backup.md)); **Fontes de uso** (`/configuracoes/uso`): estado das fontes, reimportação, uso recente e por projeto; **Preços** (`/configuracoes/precos`): valores por modelo; **Limiares dos insights** (`/configuracoes/insights`): limites e tipos ignorados |
| Segurança | **Token de acesso** (`/configuracoes/token`): "Gerar novo token" invalida o atual para a API, o MCP e os hooks |

Nas demais seções, campos são rascunhos até **Salvar alterações**. Se tentar mudar de seção com alterações pendentes, você pode continuar editando ou confirmar o descarte; algumas ações diretas, como testar uma conexão, têm seu próprio botão. A paleta Ctrl+K encontra cada seção pelo nome, como **Configurações › Backup**.

A aba **Configurações** de cada projeto fica só com os campos do projeto (nome, pasta, manifesto de versão, componentes).

## Adicionar projeto

O botão **+ Novo projeto** do início abre o modal com quatro modos:

| Modo | O que acontece |
| --- | --- |
| Pasta existente | Navega na pasta raiz (as já cadastradas aparecem marcadas) e detecta remoto do git, stack (define o tipo da ilha), versão do manifesto, última tag, CHANGELOG, `AGENTS.md` e, se você usa ai-memory, o `.ai-memory.toml` |
| Criar nova pasta | Cria a pasta, roda `git init` e gera `CHANGELOG.md`, `AGENTS.md`, `CLAUDE.md` e `.skyle.toml` |
| Só repositório | Guarda a URL do GitHub ou do GitLab e consulta commits e verificações pela API do provedor, sem cópia local |
| Ideia | Sem pasta nem kanban; **Promover**, na tela do projeto, liga a ideia a uma pasta ou repositório depois |

Antes de gravar, o modal mostra o que foi detectado e deixa marcar os arquivos. Nenhum commit é feito: no fim aparecem os comandos `git add` e `git commit` para você executar.

O Skyle grava no `AGENTS.md` só entre os marcadores `<!-- skyle:start -->` e `<!-- skyle:end -->`. Ele nunca sobrescreve o arquivo nem toca em blocos de outras ferramentas; rodar de novo substitui o bloco, sem duplicar. O `CLAUDE.md` ganha só a linha `@AGENTS.md`, para Claude Code e Codex seguirem as mesmas regras. O conteúdo do bloco está em [agentes.md](agentes.md#bloco-do-agentsmd).

A aba **Changelog** do projeto lê o `CHANGELOG.md` da pasta e mostra uma linha do tempo; as entradas com `(#N)` levam ao card.

## Projeto multirepo

Um projeto pode ter vários repositórios, os **componentes** (por exemplo `backend` e `frontend` numa pasta comum que não é repositório). Cada componente tem nome, tipo, pasta (host e container) ou repositório remoto, manifesto de versão (inclusive o arquivo `VERSION`, texto puro X.Y.Z), CHANGELOG e varredura de git próprios.

Ao escolher uma pasta assim em **Pasta existente**, o modal pergunta "Detectei N repositórios: cadastrar como componentes deste projeto?", com a lista marcável (até 2 níveis abaixo) e o nome de cada componente. Ele grava o `.skyle.toml` (com `componente = "..."`) e o bloco do Skyle no `AGENTS.md` de cada repositório, sem commit. A detecção só lista nomes de pastas e lê git, CHANGELOG, manifestos e `.skyle.toml`; pula `media/`, `node_modules/` e semelhantes.

Na interface:

- a Visão geral mostra as versões lado a lado ("backend 1.3.0 · frontend 1.2.0") com os selos;
- Commits junta os repositórios por data, com o chip do componente e o filtro;
- Changelog tem o seletor de componente e a verificação de cada um; o selo do projeto é o pior entre eles;
- **Configurações do projeto › Componentes** adiciona, edita, remove (sem apagar nada do disco) e ordena;
- o kanban filtra e mostra o chip do componente, e cada marco aceita a versão-alvo por componente.

A ilha é uma por projeto, com o tipo do primeiro componente. `#N` de qualquer componente liga ao card do projeto, e presença, tokens e tempo reconhecem o `cwd` em qualquer componente ou na pasta de cima. Projetos de um componente só continuam iguais.

## CLI `skyle init`

Para cadastrar pelo terminal (serve também para pastas fora da raiz montada), instale o pacote e rode dentro da pasta do projeto:

```bash
pip install -e backend
cd /caminho/do/projeto
skyle init
```

O comando faz a mesma detecção, pergunta workspace, slug e nome, cadastra pela API com o token da variável `SKYLE_TOKEN` e grava os mesmos arquivos, perguntando um por um. Numa pasta que não é repositório mas contém repositórios, sugere cadastrá-los como componentes. `skyle init --sim` aceita as sugestões sem perguntar; `--workspace`, `--slug` e `--nome` preenchem as respostas, e `SKYLE_URL` muda o endereço do servidor (padrão `http://127.0.0.1:8420`).

## Commits

A aba **Commits** do projeto mostra a branch atual, a última tag, a versão do manifesto e os commits recentes, com as tags e os cards citados.

- **Projeto com pasta:** o Skyle lê o git da pasta, sem rede e sem credenciais. Não faz `git fetch`: "à frente/atrás" aparece só quando o repositório já tem a referência local do remoto. No container, as pastas montadas pertencem a outro usuário; o Skyle libera o `safe.directory` só para a pasta raiz e para a pasta do projeto, nunca `*`.
- **Projeto só com repositório:** os commits vêm da API do GitHub ou do GitLab, com o token salvo em **Configurações › GitHub** ou **Configurações › GitLab**, e cache de 5 minutos. Use um token só de leitura: no GitHub, fine-grained com Contents e Metadata em "Read-only"; no GitLab, o escopo `read_api` (para um GitLab próprio, informe o endereço da instância). Depois de salvo, o token nunca volta inteiro pela API, só os 4 últimos caracteres.

**Ligação com cards.** Cite o card na mensagem do commit, como `#12` ou `(#10 #11)`. Cada citação vira uma ligação, listada no detalhe do card, e um evento, sem duplicar pelo hash. Commits de merge não ligam, porque a mensagem deles costuma citar o número do pull request.

**Prefixo dos cards.** Num repositório público, `#12` é a issue ou o pull request 12 do GitHub. Para não misturar as numerações, preencha **Prefixo dos cards** nas Configurações do projeto (por exemplo `SK`): commits e CHANGELOG passam a citar `SK-12`, e `#12` deixa de ligar. O `skyle_start` avisa o agente de qual forma usar. Commits já ligados continuam ligados.

**Rede de segurança.** Quando um commit novo cita um card em "A fazer" ou "Em andamento", o Skyle move o card para "Em testes", nunca para "Concluído". A primeira leitura de um repositório só liga, sem mover, para o histórico antigo não bagunçar o kanban.

O Skyle varre os projetos com pasta em segundo plano a cada 60 segundos (`SKYLE_INTERVALO_GIT`), a partir do último commit visto, e também ao abrir a aba Commits. Um erro de git numa pasta não afeta as outras.

## Verificação do CHANGELOG

O servidor confere o `CHANGELOG.md` de cada projeto sozinho, sem gastar tokens dos agentes: a cada 60 s, junto com a leitura do git, e ao abrir a aba Changelog. O Skyle só lê o arquivo; nunca o altera.

| Verificação | Alerta quando |
| --- | --- |
| Formato | Fora do Keep a Changelog: sem `[Unreleased]`, arquivo ilegível, seções fora de ordem, data inválida ou versão fora do SemVer (erro); categoria fora das seis padrão, seção vazia ou títulos em dois idiomas (aviso) |
| Versão | Última versão do CHANGELOG, versão do manifesto e última tag SemVer não conferem (erro); tag atrás da versão vira aviso "falta rodar o git tag". Os manifestos de **Configurações do projeto › Manifestos ignorados** ficam fora da comparação. Quando o manifesto de uma subpasta diverge (outro projeto, como um site de documentação), o aviso traz o botão **Ignorar este manifesto**, que o acrescenta à lista |
| Tags | Tag sem seção no CHANGELOG (erro) ou seção publicada sem tag (aviso). Seções mais antigas que a primeira tag são histórico: aparecem recolhidas, sem aviso |
| Atraso | Commits em código depois do último commit que alterou o CHANGELOG; merge, `chore(release)` e commits só em `docs/`, testes ou `.md` não contam (aviso) |
| Cards | Card em "Em testes" ou "Concluído" sem entrada no arquivo (aviso). "Sem entrada no CHANGELOG", no detalhe do card, com um motivo curto opcional, tira o card da verificação. Se a linha guardada no card mudou no arquivo, mas a entrada ainda cita o card, a verificação passa e a linha guardada é atualizada. Com o prefixo dos cards ligado, os cards criados antes dele valem também como `#N` |
| Pendente de commit | A linha do `skyle_done` está no CHANGELOG da pasta, mas não no do HEAD (aviso). Quando chega ao HEAD, o card fica "confirmado". Num branch que não é o principal, a linha já commitada aparece recolhida como "no branch <nome>, ainda não está no main", sem aviso, e o card só fica confirmado quando ela chega ao principal |

O CHANGELOG pode estar em português: `[Não lançado]`, `[Não publicado]` e `[Não lançada]` valem como `[Unreleased]`, e Adicionado, Alterado/Modificado, Obsoleto/Descontinuado, Removido, Corrigido e Segurança, como as categorias padrão. Misturar os dois idiomas no mesmo arquivo é aviso, não erro.

O selo do projeto aparece na Visão geral e no cartão da home: vermelho com erro, amarelo com aviso, verde com tudo certo e cinza sem CHANGELOG. Com mais de um manifesto (por exemplo `pyproject.toml` e `package.json`), escolha o que vale em **Configurações do projeto › Manifesto de versão**. Projetos só com repositório verificam formato, versão × tag, tags e cards pela API; atraso e pendente de commit ficam indisponíveis sem pasta local. **Copiar pedido para o agente** copia um texto pronto para colar no Claude Code ou no Codex.

## Estatísticas de uso

Com as [fontes de uso](instalacao.md#fontes-de-uso-opcional) ligadas, o Skyle lê os registros dos agentes de forma incremental: a primeira coleta importa o histórico e, depois, a cada 60 segundos (`SKYLE_INTERVALO_USO`), lê só o que cresceu em cada arquivo. A mesma mensagem nunca conta duas vezes; "Reimportar" relê a fonte do começo, também sem duplicar.

| Fonte | O que conta |
| --- | --- |
| Claude Code | Cada mensagem do assistente com `usage`. A saída já inclui o raciocínio |
| Codex | Cada `token_count` com passo novo, somando só o consumo do passo (`last_token_usage`), nunca o acumulado da sessão |
| ai-memory (opcional) | O log registra cada consolidação por LLM, mas não os tokens: o Skyle conta as chamadas e marca os tokens como indisponíveis |

**Projeto e card.** O uso vai para o projeto cuja pasta contém o `cwd` da sessão; sem projeto, fica em "fora dos projetos". Dentro do projeto, vai para o card quando o agente estava entre o `skyle_start` e o `skyle_done` daquele card, ou num intervalo de presença ligado a ele; fora disso, fica "sem card".

**Tipos, nunca um total.** A interface mostra os tokens sempre separados: entrada nova, saída (com o raciocínio dentro), cache lido e cache criado. O cache lido costuma ser a maior parte e custa uma fração da entrada nova.

**Custo.** A tabela de preços por modelo (US$ por milhão de tokens) guarda o preço oficial de API, com a página de onde veio e a data da consulta. Quem pesquisa é um agente, só nas páginas oficiais dos provedores, e grava pela API (`PUT /api/uso/precos/{modelo}`); o servidor não acessa a internet para isso. Um modelo sem preço público fica fora do custo, sem estimativa. O custo é sempre o **custo equivalente em API**: em planos de assinatura, não é o valor pago.

**Onde aparece.** A aba **Estatísticas** de cada projeto mostra o período (7, 14 ou 30 dias ou personalizado), a variação contra o período anterior, tokens por dia ou por semana por tipo, acerto de cache, cards mais caros, mix de modelos, o uso "sem card" e o benchmark Claude × Codex (medianas por card concluído, com o n de cada lado). O detalhe do card mostra os tokens do card por tipo e por agente. A home não mostra tokens: os totais do workspace vão para a futura página Estatísticas.

**Insights.** Regras no servidor, sem IA e sem gastar tokens, apontam o que foge do normal: contexto alto, possível loop, card caro, queda de cache, uso sem card, sessão muito longa, card lento, espera por aprovação e outras. Cada insight traz o número que o disparou, uma explicação e uma ação sugerida, e pode ser marcado "entendi" ou "ignorar este tipo". Os limiares ficam em **Configurações › Insights**.

## Tempo das tarefas

Dos mesmos registros, o Skyle lê só os horários e os tipos dos eventos e divide o tempo de cada sessão em quatro partes: modelo pensando, ferramentas rodando (com o nome da ferramenta e, nos comandos de terminal, só o nome do executável, sem argumentos), esperando você (aprovação, pergunta ou próximo pedido) e pausas acima de 30 min, que não contam no tempo ativo.

O detalhe do card mostra o tempo de relógio, o tempo ativo e a barra das quatro partes ao lado dos tokens; a aba Estatísticas, a mediana por card e por agente, os tokens por minuto ativo, o tempo por modelo e esforço e as ferramentas mais lentas.

## Variáveis de ambiente

| Variável | Padrão | Uso |
| --- | --- | --- |
| `SKYLE_DATA_DIR` | `./data` (no container, `/data`) | Pasta do banco `skyle.db` e dos anexos |
| `SKYLE_STATIC_DIR` | `frontend/dist` (no container, `/app/static`) | Build da interface |
| `SKYLE_HOST` | `127.0.0.1` (no container, `0.0.0.0`) | Endereço em que o servidor escuta |
| `SKYLE_PORT` | `8420` | Porta |
| `SKYLE_PORTA_PUBLICA` | vazio | No Docker, a porta do computador que publica o Skyle, se não for a 8420 (separe várias por vírgula). O Skyle só aceita pedidos com o cabeçalho Host `127.0.0.1:<porta>` ou `localhost:<porta>`, contra DNS rebinding |
| `SKYLE_RAIZ_PROJETOS` | nenhum (no Compose, `/projetos`) | Pasta raiz dos projetos, onde o Skyle navega e grava |
| `SKYLE_RAIZ_HOST` | nenhum (no Compose, vem de `SKYLE_PASTA_PROJETOS`) | O mesmo caminho no host, para converter os caminhos |
| `SKYLE_INTERVALO_GIT` | `60` | Segundos entre as varreduras do git; `0` desliga |
| `SKYLE_USO_CLAUDE`, `SKYLE_USO_CODEX`, `SKYLE_USO_AI_MEMORY` | nenhum (no Compose, `/fontes/...` quando `SKYLE_FONTE_*` está no `.env`) | Pastas das fontes de uso; sem a variável, a fonte fica desligada |
| `SKYLE_INTERVALO_USO` | `60` | Segundos entre as coletas de tokens; `0` desliga |
| `SKYLE_README` | `README.md` do repositório (no container, `/app/README.md`) | Arquivo servido em `/README.md`, link da seção Sobre |
| `SKYLE_TOKEN` | nenhum | Token usado pelo `skyle init`, pelos hooks e pelos agentes |
| `SKYLE_URL` | `http://127.0.0.1:8420` | Servidor usado pelo `skyle init` e conferido pelo `skyle restaurar` |
| `SKYLE_BACKUP_DIR` | nenhum (no Compose, `/backups` quando `SKYLE_PASTA_BACKUP` está no `.env`) | Pasta dos pacotes de backup; sem ela, `backups/` dentro da pasta de dados |
| `SKYLE_BACKUP_HOST` | nenhum (no Compose, vem de `SKYLE_PASTA_BACKUP`) | O mesmo caminho no host, só para mostrar na tela |
| `SKYLE_BACKUP_AUTOMATICO` | `1` | `0` desliga o backup diário e o da inicialização |
| `SKYLE_SENHA_BACKUP` | nenhum | Senha usada pelo `skyle restaurar` num pacote criptografado |

No `.env` do Docker Compose (modelo em `.env.example`): `SKYLE_PASTA_PROJETOS` (obrigatória) e `SKYLE_PASTA_BACKUP`, `SKYLE_FONTE_CLAUDE`, `SKYLE_FONTE_CODEX` e `SKYLE_FONTE_AI_MEMORY` (opcionais).
