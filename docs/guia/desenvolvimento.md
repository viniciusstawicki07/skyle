# Desenvolvimento

Português (Brasil) · [English](en/desenvolvimento.md)

Como rodar o Skyle a partir do código, testar e contribuir.

- [Estrutura](#estrutura)
- [Backend](#backend)
- [Frontend](#frontend)
- [API](#api)
- [Documentos do projeto](#documentos-do-projeto)
- [Regras para contribuir](#regras-para-contribuir)

## Estrutura

| Pasta | Conteúdo |
| --- | --- |
| `backend/` | Pacote Python `skyle`: FastAPI, SQLModel, servidor MCP, migrações Alembic e testes (Pytest) |
| `frontend/` | Interface em React + TypeScript + Vite, testes com Vitest |
| `scripts/` | Script e instalador dos hooks de presença (Windows) |
| `docs/` | Guias de uso, imagens e marca |

Pré-requisitos: Python 3.12 ou mais novo, Node.js 24 ou mais novo e Git.

## Backend

macOS e Linux:

```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
uvicorn skyle.app:criar_app --factory --reload --host 127.0.0.1 --port 8420
```

Windows (PowerShell):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn skyle.app:criar_app --factory --reload --host 127.0.0.1 --port 8420
```

O banco fica em `backend/data/skyle.db` (mude com `SKYLE_DATA_DIR`). As migrações rodam sozinhas na inicialização. Para criar uma migração depois de mudar os modelos:

```bash
alembic revision --autogenerate -m "descrição"
```

Testes, lint e análise de segurança:

```bash
pytest
pylint skyle tests
bandit -c pyproject.toml -r skyle
```

## Frontend

Em outro terminal:

```bash
cd frontend
npm install
npm run dev
```

O Vite abre em <http://127.0.0.1:5173> e repassa `/health`, `/api` e `/mcp` para o backend na porta 8420.

Testes, lint e build (o build também confere os tipos com o `tsc`):

```bash
npm test
npm run lint
npm run typecheck
npm run build
```

Depois do `npm run build`, o próprio backend serve a interface em <http://127.0.0.1:8420>.

Para testar sem dados seus, use **Explorar demonstração** na tela do token: os projetos são fictícios e nada sai da aba.

## API

Mensagens de interface ficam em `frontend/src/i18n/pt-BR.json` e `en.json`. Use `t(chave, parametros)` e preserve as mesmas chaves e parâmetros nos dois idiomas. O teste sintático rejeita texto fixo novo fora dos catálogos; `literais-tecnicos.json` é apenas para identificadores de protocolo, CSS e armazenamento. Não inclua mensagens nessa lista. Rótulos declarados fora de componentes usam `mensagensDinamicas`; os formatadores Intl recebem `idiomaAtual()`.

Confira os dois idiomas nos temas claro e escuro, no desktop e no celular. Para os hooks POSIX, rode `sh scripts/test-skyle-presenca.sh` em Linux/macOS/WSL; consulte o [guia](hooks.md). O CI usa Ubuntu e macOS.

Todas as rotas em `/api` exigem `Authorization: Bearer <token>`; `/health` é aberta. A documentação interativa fica em <http://127.0.0.1:8420/docs> (use "Authorize" com o token).

| Rotas | O que fazem |
| --- | --- |
| `GET/POST /api/workspaces`, `PATCH/DELETE /api/workspaces/{id}` | Workspaces; só exclui workspace sem projetos |
| `GET /api/workspaces/{id}/eventos`, `GET /api/workspaces/{id}/aguardando` | Atividade recente e cards em "Em testes" do workspace |
| `GET/POST /api/projetos`, `GET/PATCH/DELETE /api/projetos/{slug}` | Projetos com o estado da ilha; `?workspace_id=` filtra |
| `GET /api/projetos/{slug}/resumo` | Visão geral: ilha, marco atual, contagem por coluna, bugs abertos |
| `GET/POST /api/projetos/{slug}/cards`, `PATCH/DELETE /api/cards/{id}` | Kanban; o PATCH edita e move (`coluna`, `posicao`) |
| `GET/POST /api/projetos/{slug}/bugs`, `PATCH /api/bugs/{card_id}` | Bugs com severidade, passos, esperado e obtido; `?abertos=true` |
| `POST /api/cards/{id}/anexos`, `GET /api/anexos/{id}` | Prints (PNG, JPEG, GIF ou WebP, até 10 MB) |
| `GET/POST /api/projetos/{slug}/marcos`, `PATCH /api/marcos/{id}` | Marcos com progresso; `{"atual": true}` seleciona o marco atual, `{"concluido": true}` conclui e avança ao próximo aberto |
| `GET /api/projetos/{slug}/eventos` | Linha do tempo do projeto; `?limite=` e `?card_id=` |
| `GET /api/atividade` | Feed global com filtros (`workspace_id`, `projeto`, `ator`, `tipo`, `dias`, `desde`, `ate`) e cursor |
| `GET /api/busca?q=&limite=20` | Busca global (paleta Ctrl+K) |
| `GET /api/projetos/{slug}/changelog`, `GET /api/projetos/{slug}/verificacao` | CHANGELOG por versão e categoria e as seis verificações |
| `GET /api/projetos/{slug}/commits`, `GET /api/cards/{id}/commits` | Commits paginados (git local ou GitHub/GitLab) e commits que citam o card |
| `POST /api/projetos/{slug}/varredura` | Varre o git e verifica o CHANGELOG na hora; uma vez a cada 10 s por projeto |
| `GET/POST /api/projetos/{slug}/componentes`, `PATCH/DELETE /api/componentes/{id}`, `PUT /api/projetos/{slug}/componentes/ordem` | Componentes de um projeto multirepo |
| `GET /api/integracoes`, `PUT/DELETE /api/integracoes/{github\|gitlab}`, `POST /api/integracoes/{github\|gitlab}/testar` | Tokens do GitHub e do GitLab; a leitura devolve só os 4 últimos caracteres |
| `GET /api/uso/fontes`, `POST /api/uso/fontes/{fonte}/reimportar` | Fontes de uso; reimportar relê do começo, sem duplicar |
| `GET /api/uso/totais`, `GET /api/uso/projetos` | Tokens do período por agente e por projeto, por tipo |
| `GET /api/uso/precos`, `PUT/DELETE /api/uso/precos/{modelo}`, `GET /api/uso/precos/consulta` | Preços oficiais por modelo, com fonte e data |
| `GET /api/projetos/{slug}/estatisticas` | Aba Estatísticas (`?dias=` ou `?desde=&ate=`) |
| `GET /api/workspaces/{id}/uso-semana`, `GET /api/cards/{id}/uso` | Tokens da semana do workspace e tokens e tempo do card |
| `GET /api/sessoes/{hash}` | Página de sessão: chamadas, compactações, ferramentas e tempo |
| `POST /api/token/rotacionar`, `GET /api/agentes/status` | Troca do token e último sinal de MCP e de hooks por agente |
| `GET /api/pastas`, `POST /api/pastas/detectar`, `POST /api/pastas/gravar` | Navegação na pasta raiz, detecção e gravação dos arquivos do cadastro |
| `GET /api/sobre` | Versão, pasta raiz e caminho do banco |
| `GET /api/backup`, `PUT /api/backup/config`, `POST /api/backup/agora` | Backup local: situação, configuração (a senha nunca volta) e "Fazer agora" |
| `GET /api/backup/pacotes/{nome}`, `POST /api/backup/restaurar`, `POST /api/backup/restaurar/envio` | Download de um pacote e restauração da lista ou de um `.zip` enviado |

Exemplo com `curl` (no PowerShell, use `curl.exe` e `$env:SKYLE_TOKEN`):

```bash
curl -H "Authorization: Bearer $SKYLE_TOKEN" -H "Content-Type: application/json" \
  -d '{"nome":"Pessoal","cor":"#2BB7A8"}' http://127.0.0.1:8420/api/workspaces
curl -H "Authorization: Bearer $SKYLE_TOKEN" -H "Content-Type: application/json" \
  -d '{"workspace_id":1,"slug":"meu-projeto","nome":"Meu projeto"}' http://127.0.0.1:8420/api/projetos
curl -H "Authorization: Bearer $SKYLE_TOKEN" -H "Content-Type: application/json" \
  -d '{"titulo":"Exportar PDF","tipo":"feature"}' http://127.0.0.1:8420/api/projetos/meu-projeto/cards
curl -X PATCH -H "Authorization: Bearer $SKYLE_TOKEN" -H "Content-Type: application/json" \
  -d '{"coluna":"doing"}' http://127.0.0.1:8420/api/cards/1
```

## Documentos do projeto

- [`CONTRIBUTING.md`](../../CONTRIBUTING.md): como abrir issues e pull requests.
- [`ROADMAP.md`](../../ROADMAP.md): o que vem a seguir.
- [`docs/marca/`](../marca/): símbolo, tokens de cor (claro e escuro), fontes e movimento.
- [`video/`](../../video/): o código do trailer, feito com a interface real no modo demonstração.

## Regras para contribuir

- Siga o princípio "feito para qualquer pessoa": nada de caminhos, nomes de projetos, empresa ou ferramentas pessoais no código, nos testes, na documentação ou nos exemplos. O que é de um usuário vai para configuração.
- Interface e guias em português e inglês.
- Toda animação respeita `prefers-reduced-motion`.
- Use os tokens de [`docs/marca/`](../marca/); não invente cores nem fontes.
- Toda mudança de código ou de comportamento ganha uma linha no `CHANGELOG.md`, em `[Unreleased]`, no formato Keep a Changelog.
- Rode testes, lint e build antes de abrir o pull request.


## Verificação de dados pessoais

Copie `.skyle-termos-pessoais.example.json` para `.skyle-termos-pessoais.local.json` e substitua os exemplos pelos termos privados que deseja impedir (nomes, e-mails, empresas, caminhos e projetos). A lista real é ignorada pelo Git e pelo Docker. Rode `python scripts/verificar-dados-pessoais.py`; lista ausente ou inválida também falha. A saída informa somente arquivo e linha. O script cobre arquivos versionados e novos não ignorados. O endereço do repositório oficial (`REPOSITORIO_OFICIAL`) vale em qualquer arquivo. No CI, a lista vem do segredo `SKYLE_TERMOS_PESSOAIS` do repositório (`--termos-env SKYLE_TERMOS_PESSOAIS`); pull requests de forks não recebem segredos, então a verificação roda de novo depois do merge.

## Licenças

O Skyle é AGPL-3.0-or-later. Todo arquivo de código começa com `SPDX-License-Identifier: AGPL-3.0-or-later`; `python scripts/verificar_spdx.py` confere e `--corrigir` acrescenta onde falta. Ao mudar uma dependência do backend ou de produção da interface, rode com o Python do backend `python scripts/licencas_terceiros.py --gerar` para regravar o `THIRD-PARTY-NOTICES.md`; sem `--gerar`, o script (e o `tests/test_licencas.py`) falha quando uma dependência que vai no instalador ou na imagem não tem licença conhecida, tem licença fora da lista de compatíveis com a AGPL ou falta nos avisos. O nome e a logo ficam fora da licença (`TRADEMARKS.md`).
