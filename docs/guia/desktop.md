# Versão desktop

Português (Brasil) · [English](en/desktop.md)

A versão desktop é o mesmo Skyle numa janela nativa: a interface já compilada, o servidor da API e o MCP rodam no mesmo processo, em `127.0.0.1:8420`, com um ícone na bandeja. Hooks de presença, MCP, endpoints e token são os mesmos do Docker, então os agentes não percebem a troca.

Há instaladores para Windows, macOS e Linux, gerados pelo GitHub Actions a cada versão, e um aviso de atualização dentro do próprio Skyle. O Docker continua funcionando como antes. Os instaladores ainda não têm assinatura de código; até lá, o sistema pode mostrar um aviso na primeira abertura (veja [Instalar](#instalar)).

- [Requisitos](#requisitos)
- [Instalar](#instalar)
- [Migrar do Docker usando o instalador](#migrar-do-docker-usando-o-instalador)
- [Usar](#usar)
- [Atualizações](#atualizações)
- [Pastas e dados](#pastas-e-dados)
- [Desinstalar](#desinstalar)
- [Voltar ao Docker](#voltar-ao-docker)
- [Problemas comuns](#problemas-comuns)
- [Gerar a partir do código](#gerar-a-partir-do-código)
- [Nuitka](#nuitka)

## Requisitos

| Sistema | Requisitos |
| --- | --- |
| Windows 10 ou 11 (x64) | **Microsoft Edge WebView2 Runtime**, que já vem no Windows 11 e na maioria dos Windows 10 atualizados. Se faltar, o Skyle avisa e oferece abrir a [página oficial da Microsoft](https://developer.microsoft.com/microsoft-edge/webview2/). |
| macOS 12 ou mais novo (Apple Silicon) | Nada além do sistema: a janela usa o WebKit do macOS. |
| Linux x86_64 com sessão gráfica | **GTK 3** e **WebKitGTK 4.1** do sistema, e uma distribuição com glibc 2.39 ou mais nova (Ubuntu 24.04, Fedora 40 ou equivalentes). Se faltar algo, o Skyle mostra o comando de instalação para Debian/Ubuntu, Fedora e Arch. |

Os comandos para o Linux, se o Skyle avisar que falta o GTK ou o WebKitGTK:

```bash
sudo apt install gir1.2-gtk-3.0 gir1.2-webkit2-4.1     # Debian/Ubuntu
sudo dnf install gtk3 webkit2gtk4.1                     # Fedora
sudo pacman -S gtk3 webkit2gtk-4.1                      # Arch
```

## Instalar

Baixe o arquivo do seu sistema na página de releases do Skyle. Cada release traz um `SHA256SUMS`; para conferir o download à mão, compare a soma do arquivo com a linha dele (`certutil -hashfile <arquivo> SHA256` no Windows, `shasum -a 256 <arquivo>` no macOS, `sha256sum <arquivo>` no Linux).

- **Windows:** `Skyle-<versão>-windows-x64-setup.exe`. Instala só para o seu usuário, sem pedir administrador, em `%LOCALAPPDATA%\Programs\Skyle`, com atalho no menu Iniciar. Sem assinatura, o SmartScreen pode mostrar "O Windows protegeu o computador": clique em **Mais informações › Executar assim mesmo**.
- **macOS:** `Skyle-<versão>-macos-arm64.dmg`. Abra o `.dmg` e arraste o Skyle para **Aplicativos**. Sem assinatura, a primeira abertura é bloqueada: abra **Ajustes do Sistema › Privacidade e Segurança** e clique em **Abrir Mesmo Assim** (ou clique no Skyle com o botão direito e escolha **Abrir**).
- **Linux:** `Skyle-<versão>-linux-x86_64.AppImage`. Guarde o arquivo num lugar fixo (por exemplo, `~/Aplicativos`), dê permissão de execução com `chmod +x Skyle-*.AppImage` e abra. As atualizações trocam o arquivo no mesmo lugar.

Instalar ou atualizar nunca mexe na pasta de dados (veja [Pastas e dados](#pastas-e-dados)).

## Migrar do Docker usando o instalador

A migração usa o pacote de backup `.zip` (formato 1, veja [backup](backup.md)) e preserva o token de acesso, para os hooks e o MCP continuarem funcionando sem mudar nada. Nada aqui apaga o volume do Docker, então dá para voltar atrás em qualquer passo.

**Preparar**

1. No Skyle do Docker, abra **Configurações › Backup** e clique em **Fazer agora**. Anote a contagem de cards do pacote.
2. Confira que a variável de usuário `SKYLE_TOKEN` existe (os hooks e o MCP a usam). Você vai precisar do valor dela se o pacote foi gerado sem os segredos, que é o modo padrão.
3. Baixe o instalador do seu sistema e confira o SHA-256 (veja [Instalar](#instalar)).

**Trocar**

4. Na pasta do `docker-compose.yml`, desligue o container **sem `-v`**, para o volume `skyle-dados` continuar guardado:

   ```bash
   docker compose down
   ```

   Confira com `docker ps` que o container `skyle` não aparece mais. O desktop precisa da porta 8420 livre; com o container no ar, ele avisa e não abre.
5. Rode o instalador. No fim, deixe marcado **Abrir o Skyle**.
6. A janela abre já autenticada, na tela inicial, com **Importar de um backup do Skyle**. Escolha o pacote do passo 1 e clique em **Importar**.
   - Pacote **sem os segredos**: o Skyle pede o **token antigo**; cole o valor de `SKYLE_TOKEN`.
   - Pacote **criptografado**: informe a senha do backup.
   - Pacote **com os segredos**: o token do pacote é mantido.
7. Confira o resumo: a contagem de cards precisa ser a do passo 1. Os projetos que tinham pasta passam a usar o caminho nativo (o que era `/projetos/...` vira o caminho do seu computador). Clique em **Abrir o Skyle**.

**Configurar**

8. Em **Configurações › Pastas**, escolha a pasta raiz dos projetos, os transcritos do Claude Code, as sessões do Codex, os logs do ai-memory (se usar) e a pasta de backup (a mesma pasta que o Docker usava serve). Salve e clique em **Reiniciar o servidor agora**.
9. Em **Configurações › Sobre**, confira que o modo é **Aplicativo desktop** e a versão é a instalada.
10. Na bandeja, ligue **Iniciar com o sistema**: o Skyle passa a subir sozinho no login, só na bandeja, a partir do caminho instalado.

**Conferir os agentes**

11. Num agente (Claude Code ou Codex), chame qualquer ferramenta do Skyle: ela responde sem pedir token novo. Com o agente trabalhando, a presença aparece na home.
12. Em **Configurações › Backup**, clique em **Fazer agora** e confira o pacote novo na pasta de backup.

A importação só é aceita num desktop ainda sem dados. Para trocar todos os dados depois, use **Configurações › Backup › Restaurar**, que antes guarda uma cópia do estado atual.

## Usar

- **Janela e bandeja.** O ícone do Skyle fica na área de notificação (no macOS, na barra de menus), com **Abrir o Skyle**, **Iniciar com o sistema** e **Sair**; quando há versão nova, aparece também **Atualizar para a X**. Fechar a janela só a esconde: o servidor continua no ar, porque o MCP e os hooks dos agentes dependem dele. Só **Sair** para tudo.
- **Instância única.** Abrir o Skyle de novo traz a janela que já existe para a frente, em vez de abrir outra.
- **Iniciar com o sistema.** Liga e desliga sem administrador, só para o seu usuário: no Windows, o valor `Skyle` em `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run`; no macOS, `~/Library/LaunchAgents/io.skyle.desktop.plist`; no Linux, `~/.config/autostart/skyle.desktop`. O comando aponta para o executável instalado (no Linux, o arquivo AppImage) e é regravado a cada abertura, então continua certo depois de uma atualização. O Skyle abre direto na bandeja.
- **Token.** A janela entra sozinha, sem colar o token: o aplicativo o entrega à interface, e por isso "Sair deste navegador" não aparece no desktop. Os agentes continuam usando a variável `SKYLE_TOKEN`. Para trocar o token, use **Configurações › Token de acesso › Gerar novo token**: a janela passa a usar o novo na hora.
- **Porta 8420.** O desktop sempre usa `127.0.0.1:8420`. Se ela estiver ocupada, ele mostra quem está usando (por exemplo, o container do Skyle) e como resolver, e não abre. Ele nunca troca de porta sozinho, porque os hooks e o MCP apontam para ela.

## Atualizações

Uma vez por dia, o Skyle consulta a release mais recente pela API pública do GitHub, sem token. A consulta usa cache e ETag (uma resposta "nada mudou" não gasta o limite de requisições) e, se o limite acabar, espera o horário que o GitHub informa.

- **Aviso.** Quando há versão nova, o painel mostra um aviso com a versão e as novidades da seção do CHANGELOG, e a bandeja mostra uma notificação. **Agora não** esconde o aviso daquela versão.
- **Atualizar.** Nada é baixado nem instalado sem o seu clique. Ao clicar em **Atualizar**, o Skyle:
  1. baixa o instalador do seu sistema, só de `github.com`, `objects.githubusercontent.com` e `release-assets.githubusercontent.com`, por HTTPS, sem seguir redirecionamentos para outros domínios;
  2. confere o SHA-256 com o `SHA256SUMS` da mesma release; se não conferir, apaga o arquivo, avisa e não instala nada;
  3. faz um backup no formato atual (`skyle-...-antes-de-atualizar.zip`);
  4. no Windows, fecha o servidor e a janela, roda o instalador em modo silencioso e abre o Skyle de novo; no Linux, troca o AppImage no mesmo lugar e abre de novo; no macOS, abre o `.dmg` conferido com as instruções (feche pela bandeja, arraste para **Aplicativos** substituindo o antigo e abra).
- **Configurações › Atualizações.** Liga e desliga a verificação, inclui pré-releases (versões de teste; o padrão é só o canal estável), verifica agora e escolhe o repositório consultado (vazio = o oficial). Enquanto o repositório não for público ou não responder, aparece "Verificação de atualização indisponível", sem erro.
- **Configurações › Sobre** mostra a versão instalada, o modo (desktop ou Docker), a última verificação e o link da release.
- **Docker.** O aviso aparece igual, mas no lugar do botão mostra os comandos para atualizar a imagem, na pasta do repositório: `git pull` e `docker compose up -d --build`. O volume com os dados continua.

### Migrações seguras

Quando uma versão nova precisa atualizar o banco, o Skyle faz antes um backup completo (`skyle-...-antes-de-migrar.zip`, na pasta de backup) e uma cópia do banco em `backups/`. Se a migração falhar, o banco volta exatamente ao estado de antes e o Skyle não abre, para nunca trabalhar com dados pela metade. A mensagem mostra o erro, onde está o backup e como continuar:

1. reinstale a versão que você usava (página de releases);
2. abra-a: os dados continuam lá. Se faltar algo, use **Configurações › Backup › Restaurar** e escolha o pacote indicado.

O detalhe fica em `migracao-falhou.json` e em `logs/skyle.log`, na pasta de dados. No Docker, a mesma explicação vai para o log do container.

## Pastas e dados

O banco, os anexos, os backups (quando não há uma pasta de backup escolhida) e os logs ficam na pasta de dados do usuário do sistema, separada da pasta do programa:

| Sistema | Pasta de dados | Programa |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\Skyle` | `%LOCALAPPDATA%\Programs\Skyle` |
| macOS | `~/Library/Application Support/Skyle` | `/Applications/Skyle.app` |
| Linux | `~/.local/share/Skyle` (ou `$XDG_DATA_HOME/Skyle`) | o arquivo AppImage |

A pasta de dados aparece em **Configurações › Sobre**, com um botão para abri-la. O log fica em `logs/skyle.log`, dentro dela.

Em **Configurações › Pastas** você escolhe, com caminhos completos deste computador:

- a **pasta raiz dos projetos** (o Skyle lê o git e cria os arquivos dos projetos só dentro dela);
- as **fontes de uso**: os transcritos do Claude Code (a pasta `projects` dentro de `.claude`), as sessões do Codex (só `.codex/sessions`, nunca a `.codex` inteira, que guarda o login) e, se você usa, os logs do ai-memory;
- a **pasta de backup**, de preferência em outro disco ou numa pasta sincronizada.

Não há conversão de caminho: o desktop lê e abre no editor o mesmo caminho. As pastas ficam em `desktop.json`, na pasta de dados, fora do banco: um backup não leva os caminhos de uma máquina para outra. Depois de salvar, clique em **Reiniciar o servidor agora**; o servidor volta em alguns segundos, na mesma porta, sem fechar o aplicativo.

No Docker nada muda: as pastas continuam vindo do `.env` (`SKYLE_PASTA_PROJETOS`, `SKYLE_FONTE_*` e `SKYLE_PASTA_BACKUP`).

## Desinstalar

- **Windows:** **Configurações do Windows › Aplicativos › Skyle › Desinstalar** (ou o atalho do desinstalador). O desinstalador espera o Skyle fechar, remove o programa e o "Iniciar com o sistema" e pergunta se é para **manter os dados**. "Sim" é o padrão: a pasta `%LOCALAPPDATA%\Skyle` continua e uma nova instalação a usa. Só "Não" apaga a pasta. Uma desinstalação silenciosa (`/VERYSILENT`) sempre mantém os dados.
- **macOS:** desligue **Iniciar com o sistema** na bandeja, use **Sair** e mova o Skyle de **Aplicativos** para o Lixo. Os dados ficam em `~/Library/Application Support/Skyle` até você apagar.
- **Linux:** desligue **Iniciar com o sistema**, use **Sair** e apague o arquivo AppImage. Os dados ficam em `~/.local/share/Skyle`.

## Voltar ao Docker

1. No desktop, faça um backup em **Configurações › Backup › Fazer agora**.
2. Desligue **Iniciar com o sistema** na bandeja e use **Sair**.
3. Suba o container de novo, na pasta do `docker-compose.yml`:

   ```bash
   docker compose up -d
   ```

   O volume guardado volta com os dados de antes da migração. Para levar também o que mudou no desktop, restaure o backup do passo 1 em **Configurações › Backup › Restaurar**. Os caminhos dos projetos voltam a ser convertidos para `/projetos/...` a partir da pasta raiz do `.env`.

## Problemas comuns

- **"A porta 8420 já está sendo usada por outro Skyle"**: o container ainda está no ar. Rode `docker compose down` (sem `-v`) e abra o Skyle de novo.
- **"A porta 8420 está sendo usada por ..."**: outro programa ocupou a porta. Feche-o; o Skyle não muda de porta.
- **"Falta o WebView2"** (Windows): instale o runtime pela página oficial da Microsoft e abra o Skyle de novo.
- **"Falta um componente do sistema"** (Linux): instale o GTK e o WebKitGTK com o comando mostrado (veja [Requisitos](#requisitos)). Sem sessão gráfica, use o servidor com `python -m skyle`.
- **"A atualização do banco falhou"**: veja [Migrações seguras](#migrações-seguras).
- **"Verificação de atualização indisponível"**: o repositório consultado não é público ou não respondeu. Não é erro; o Skyle tenta de novo mais tarde.
- **A janela não aparece**: o Skyle pode estar só na bandeja (por exemplo, iniciado com o sistema). Clique no ícone ou abra o Skyle de novo.
- **O servidor não iniciou**: veja `logs/skyle.log` na pasta de dados.
- **Testar o executável com o container no ar**: a variável `SKYLE_PORT` muda a porta só para testes, junto com `SKYLE_DATA_DIR` apontando para uma pasta temporária. Os agentes continuam apontando para a 8420.

## Gerar a partir do código

Na raiz do repositório, com o ambiente do backend (Python 3.12 ou mais novo e Node.js 24, como no [guia de desenvolvimento](desenvolvimento.md)):

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[desktop,empacotar]"   # macOS/Linux: .venv/bin/python
cd ..
backend/.venv/Scripts/python scripts/empacotar_desktop.py
backend/.venv/Scripts/python scripts/empacotar_desktop.py --instalador --versao 1.3.0
```

O script compila a interface (`npm run build`), desenha o ícone a partir de `docs/marca/skyle-mark.svg` e chama o PyInstaller em **modo pasta** (`onedir`): o resultado fica em `dist/desktop/Skyle/` (no macOS, também `dist/desktop/Skyle.app`). Com `--instalador`, gera o instalador do sistema em `dist/instaladores/`: Inno Setup 6 no Windows (`ISCC` no PATH ou na variável `ISCC`), `hdiutil` no macOS e `appimagetool` no Linux (no PATH ou na variável `APPIMAGETOOL`). Use `--sem-interface` para reaproveitar um `frontend/dist` já compilado. No Linux, instale antes o PyGObject (`pip install PyGObject pycairo`, com `libgirepository-2.0-dev` e `libcairo2-dev`).

Por que modo pasta: o modo arquivo único (`--onefile`) extrai tudo para uma pasta temporária a cada abertura, o que dispara mais falsos positivos de antivírus e deixa a abertura lenta. O UPX também fica desligado pelo mesmo motivo.

O workflow `.github/workflows/desktop.yml` faz o mesmo nos três sistemas: numa tag do projeto (`vX.Y.Z`, ou `vX.Y.Z-sufixo` para pré-release) ele publica a Release com os três instaladores, as notas da seção do CHANGELOG (`scripts/notas_da_release.py`) e o `SHA256SUMS`; num pull request, só gera os instaladores para validar o build.

Para testar sem gerar o executável: `python -m skyle.desktop`. Para testar o atualizador sem rede, há uma release falsa em `backend/tests/release_falsa.py`; aponte o Skyle para ela com `SKYLE_ATUALIZACAO_TESTE=http://127.0.0.1:<porta>` (só aceita endereços locais).

## Nuitka

O [Nuitka](https://nuitka.net/) compila o Python para C e é a alternativa ao PyInstaller se um antivírus implicar com o executável. Ele foi testado no Windows. O PyInstaller em modo pasta continua sendo o empacotador dos instaladores. A solução definitiva para os avisos de antivírus e do sistema é a assinatura de código, ainda pendente.

```bash
backend/.venv/Scripts/python -m pip install nuitka
backend/.venv/Scripts/python -m nuitka --standalone --assume-yes-for-downloads \
  --windows-console-mode=disable --include-package=skyle --include-package=uvicorn \
  --include-distribution-metadata=skyle \
  --include-data-dir=frontend/dist=static \
  --include-data-files=README.md=README.md \
  --include-data-files=docs/marca/skyle-mark.svg=marca/skyle-mark.svg \
  --include-raw-dir=backend/skyle/migrations=skyle/migrations \
  --windows-icon-from-ico=build/desktop/skyle.ico --output-filename=Skyle.exe \
  --output-dir=dist/nuitka backend/skyle/desktop/__main__.py
```
