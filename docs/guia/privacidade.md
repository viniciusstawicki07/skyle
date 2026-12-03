# Privacidade e segurança

Português (Brasil) · [English](en/privacidade.md)

O Skyle foi feito para rodar só na sua máquina e guardar só o necessário.

## Só local

- O servidor escuta em `127.0.0.1:8420`. No Docker, a porta é publicada só em `127.0.0.1`, então o painel não fica acessível pela rede.
- Não há conta, nuvem nem telemetria. O servidor não acessa a internet, com uma exceção que você liga: a consulta de commits pela API do GitHub ou do GitLab para projetos só com repositório.
- Os dados ficam num SQLite e numa pasta de anexos: no volume Docker `skyle-dados` ou na pasta definida em `SKYLE_DATA_DIR`.

## Token

- Na primeira execução, o Skyle gera um token e o mostra uma única vez no log. A API e o MCP exigem `Authorization: Bearer <token>`; só `/health` é aberta.
- O painel nunca devolve o token por uma rota pública. O navegador guarda o token validado só localmente.
- **Configurações › Token de acesso › Gerar novo token** troca o token: o anterior para na hora para a API, o MCP e os hooks.
- Guarde o token numa variável de ambiente do seu usuário (`SKYLE_TOKEN`) e num gerenciador de senhas, nunca num arquivo do repositório.

## O que é coletado

As [fontes de uso](instalacao.md#fontes-de-uso-opcional) leem os registros de Claude Code e Codex, que têm as conversas inteiras. Deles, o Skyle guarda **só números e metadados**:

- agente, modelo, esforço de raciocínio e horário;
- tokens de entrada, saída, cache lido, cache criado e raciocínio;
- a pasta de trabalho (`cwd`), para achar o projeto;
- horários e tipos dos eventos (pedido, resposta, chamada e resultado de ferramenta), para o tempo das tarefas;
- o nome da ferramenta e, nos comandos de terminal, só o nome do executável (`pytest`, `npm`), sem argumentos.

Os hooks de presença enviam o evento, a ferramenta e só o nome-base do arquivo. A presença é temporária e não vira histórico.

## O que nunca é coletado

- O texto de prompts, respostas, comandos, saídas e resultados de ferramentas. Nada disso é guardado, registrado em log nem devolvido pela API.
- Caminhos completos de arquivos tocados pelos agentes.
- Ids brutos: os ids de sessão e de mensagem e os nomes dos arquivos de registro ficam só como hash.
- Credenciais dos agentes: monte só as pastas de sessões e de transcritos, nunca a pasta de configuração inteira (ela tem arquivos de autenticação). As montagens das fontes são somente leitura.

## Tokens de git

- Use tokens só de leitura: no GitHub, fine-grained com Contents e Metadata em "Read-only"; no GitLab, o escopo `read_api`.
- Depois de salvo, o token nunca volta inteiro pela API (só os 4 últimos caracteres) e não vai para log nem evento.

## Arquivos dos seus projetos

- O Skyle lê git, CHANGELOG, manifestos e `.skyle.toml` das pastas cadastradas. Ele nunca abre outros arquivos do projeto.
- Ele só escreve quando você confirma no cadastro: `.skyle.toml`, o bloco do Skyle no `AGENTS.md` (entre marcadores), a linha `@AGENTS.md` no `CLAUDE.md` e o `CHANGELOG.md` de uma pasta nova. Nunca faz commit.
- A navegação e a gravação ficam limitadas à pasta raiz configurada. Monte-a com `:ro` se quiser só leitura; o Skyle então mostra os arquivos para você criar à mão.

## Modo demonstração

Os projetos da demonstração são fictícios e vivem só na memória da aba. Nada do que você faz nesse modo chega ao banco, à pasta de projetos nem ao token.

## Backup

Os pacotes de backup ficam só na pasta que você escolheu. Por padrão eles saem **sem** o token do Skyle e os tokens do GitHub e do GitLab; você pode criptografá-los com senha (AES-256-GCM) ou, com aviso, incluir os segredos abertos. A senha do backup fica nesta máquina e nunca entra no pacote. Veja [backup.md](backup.md).

## Prints dos bugs

Os prints colados nos bugs ficam na pasta de anexos local (PNG, JPEG, GIF ou WebP, até 10 MB) e só são servidos pela API autenticada.
