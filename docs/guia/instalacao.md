# Instalação

Português (Brasil) · [English](en/instalacao.md)

O Skyle roda na sua máquina, num container Docker ou direto com Python. Nos dois casos ele escuta só em `127.0.0.1:8420`.

- [Com Docker (recomendado)](#com-docker-recomendado)
- [Sem Docker](#sem-docker)
- [Primeiro acesso](#primeiro-acesso)
- [Fontes de uso (opcional)](#fontes-de-uso-opcional)
- [Parar, atualizar e guardar os dados](#parar-atualizar-e-guardar-os-dados)

A primeira parte da versão desktop (janela nativa e ícone na bandeja, gerada a partir do código no Windows) está no [guia do desktop](desktop.md), com a migração do Docker. Os instaladores para Windows, macOS e Linux vêm nas próximas etapas da v2.

## Com Docker (recomendado)

Pré-requisitos: Git e Docker (Docker Desktop no Windows e no macOS, Docker Engine com o plugin Compose no Linux).

**1. Clone o repositório.**

```bash
git clone <endereço-do-repositório> skyle
cd skyle
```

**2. Diga onde ficam os seus projetos.** Copie o `.env.example` para `.env`, ao lado do `docker-compose.yml` (o `.env` fica fora do Git), e informe a pasta que reúne os projetos que você quer acompanhar:

```dotenv
# Windows: SKYLE_PASTA_PROJETOS=C:/Projetos
# macOS:   SKYLE_PASTA_PROJETOS=/Users/voce/Projetos
# Linux:   SKYLE_PASTA_PROJETOS=/home/voce/projetos
SKYLE_PASTA_PROJETOS=/caminho/para/seus/projetos
```

Ela aparece como `/projetos` dentro do container, com escrita. O Skyle guarda o caminho do host e o do container e converte um no outro; a navegação e a gravação de arquivos ficam limitadas a essa pasta.

**3. Construa e inicie.**

```bash
docker compose up -d --build
```

Confira se o servidor respondeu:

```bash
curl --fail http://127.0.0.1:8420/health
```

A resposta traz `"status":"ok"` e a versão. No PowerShell, use `curl.exe` no lugar de `curl`.

Sem o Compose, o equivalente é:

```bash
docker build -t skyle:local .
docker run -d --name skyle -p 127.0.0.1:8420:8420 \
  -v skyle-dados:/data \
  -v /caminho/para/seus/projetos:/projetos \
  -e SKYLE_RAIZ_PROJETOS=/projetos \
  -e SKYLE_RAIZ_HOST=/caminho/para/seus/projetos \
  skyle:local
```

No container o servidor escuta em `0.0.0.0`, porque dentro dele `127.0.0.1` não é alcançável pela porta publicada. Quem restringe o acesso à sua máquina é o `127.0.0.1:8420:8420` da publicação da porta.

## Sem Docker

Pré-requisitos: Python 3.12 ou mais novo, Node.js 24 ou mais novo e Git.

macOS e Linux (bash ou zsh), na raiz do repositório:

```bash
cd backend
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
cd ../frontend
npm ci
npm run build
cd ..

export SKYLE_RAIZ_PROJETOS="$HOME/projetos"        # pasta existente com os seus projetos
export SKYLE_DATA_DIR="$PWD/backend/data"          # banco e anexos
export SKYLE_STATIC_DIR="$PWD/frontend/dist"       # interface compilada

cd backend
python -m uvicorn skyle.app:criar_app --factory --host 127.0.0.1 --port 8420
```

Windows (PowerShell), na raiz do repositório:

```powershell
Push-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
Pop-Location

Push-Location frontend
npm ci
npm run build
Pop-Location

$env:SKYLE_RAIZ_PROJETOS = "C:\Projetos"
$env:SKYLE_DATA_DIR = Join-Path (Resolve-Path .\backend).Path "data"
$env:SKYLE_STATIC_DIR = Join-Path (Resolve-Path .\frontend).Path "dist"

Push-Location backend
.\.venv\Scripts\python.exe -m uvicorn skyle.app:criar_app --factory --host 127.0.0.1 --port 8420
```

O banco fica em `backend/data/skyle.db` e os anexos em `backend/data/anexos`. Sem Docker, `SKYLE_RAIZ_PROJETOS` aponta direto para a pasta real e não há conversão de caminhos. A instalação sem Docker não lê o `.env`: defina as variáveis no terminal ou nas variáveis de ambiente do seu usuário. A lista completa está em [configuracao.md](configuracao.md#variáveis-de-ambiente).

## Primeiro acesso

O idioma segue o navegador (português como padrão para idiomas não suportados). Para escolher manualmente, use **Configurações › Aparência › Idioma da interface** e salve. A instalação dos hooks nos três sistemas e os testes no WSL estão no [guia de hooks](hooks.md).

Na primeira execução, o Skyle gera o token de acesso, guarda-o no banco e o mostra **uma única vez** no log:

```bash
docker compose logs skyle
```

Sem Docker, o token aparece no terminal em que o servidor iniciou. Guarde-o fora do repositório, de preferência num gerenciador de senhas: a API e o MCP exigem o cabeçalho `Authorization: Bearer <token>`, e o painel nunca mostra o token por uma rota pública.

Abra <http://127.0.0.1:8420> e informe o token. Ele fica guardado só nesse navegador. Depois, o Skyle guia a criação do primeiro workspace e mostra as configurações de Claude Code e Codex (veja [agentes.md](agentes.md)).

Quer conhecer antes? Na tela do token, **Explorar demonstração** abre projetos fictícios. Tudo o que você fizer nesse modo fica só na memória da aba: nada chega ao banco, à pasta de projetos nem ao token. **Voltar aos meus dados** encerra a demonstração.

## Fontes de uso (opcional)

O Skyle mede tokens e tempo de Claude Code e Codex lendo os registros que eles já gravam, sem custo para os agentes. Cada fonte é opcional. No Docker, acrescente ao `.env` só as pastas que quiser acompanhar:

```dotenv
# Transcritos do Claude Code: só esta pasta
SKYLE_FONTE_CLAUDE=~/.claude/projects
# Sessões do Codex: só esta pasta, nunca a ~/.codex inteira (ela tem credenciais)
SKYLE_FONTE_CODEX=~/.codex/sessions
# Logs do ai-memory, se você usa: só a pasta de logs, nunca a pasta de dados
SKYLE_FONTE_AI_MEMORY=/caminho/para/os/logs/do/ai-memory
```

Troque `~` pelo caminho completo da sua pasta de usuário (no Windows, algo como `C:/Users/voce`). O Compose monta cada pasta **somente leitura** em `/fontes/claude`, `/fontes/codex` e `/fontes/ai-memory`. Sem a variável, a fonte fica desligada e **Configurações › Fontes de uso** diz qual variável falta. Rode `docker compose up -d --build` depois de mudar o `.env`.

Sem Docker, use `SKYLE_USO_CLAUDE`, `SKYLE_USO_CODEX` e `SKYLE_USO_AI_MEMORY` com os mesmos caminhos. O que é lido e o que nunca é guardado está em [privacidade.md](privacidade.md).

## Parar, atualizar e guardar os dados

- `docker compose stop` e `docker compose start` param e iniciam de novo.
- Para atualizar, traga a versão nova do repositório e rode `docker compose up -d --build`. As migrações do banco rodam sozinhas na inicialização, e as que mexem em dados guardam antes uma cópia do banco.
- Os dados ficam no volume nomeado `skyle-dados` (`/data/skyle.db` e `/data/anexos` dentro do container). **Não use `docker compose down -v`** se quiser preservá-los: o `-v` apaga o volume.
- O backup local fica em **Configurações › Backup**: um pacote por dia, retenção de 7 diários, 4 semanais e 6 mensais e restauração pela tela ou pela CLI. Defina `SKYLE_PASTA_BACKUP` no `.env` para os pacotes ficarem fora do volume dos dados. Detalhes em [backup.md](backup.md).
