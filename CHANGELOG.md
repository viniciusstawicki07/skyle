# Changelog

Todas as mudanças relevantes deste projeto são registradas aqui.

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa [Versionamento Semântico](https://semver.org/lang/pt-BR/).

## [Unreleased]

## [1.8.0] - 2026-12-08

### Added

- Antigravity (Google) como agente pronto: cor própria tirada dos tokens da marca (roxo, com contraste AA nos dois temas), avatar com as iniciais AG, presença, faíscas na ilha, filtros de autor e estatísticas aceitam `antigravity`; o MCP o reconhece pelo `clientInfo` ou por `agente=antigravity` (#2, #174).
- Configurações › Agentes › Conectar o Antigravity: trecho pronto para o arquivo global `~/.gemini/config/mcp_config.json`, com `serverUrl` e cabeçalho `Authorization`; a documentação do Antigravity não prevê variável de ambiente nos cabeçalhos, então o trecho leva um marcador no lugar do token, que nunca vai para o `.agents/mcp_config.json` do projeto (#2, #174).
- Hooks de presença do Antigravity (`SessionStart`, `PreToolUse`, `PostToolUse` e `Stop`) no arquivo global `~/.gemini/config/hooks.json`, num grupo `skyle-presenca` que preserva os outros. Os instaladores ganham `antigravity` e `todos` (Windows com `-Simular`; POSIX simula sem `--apply`); os scripts de presença aceitam `antigravity` com as mesmas regras de segurança e respondem em stdout o `{"decision":"allow"}` que o Antigravity pede, sem aprovar nem bloquear nada (#2, #174).
- Guias de agentes e de hooks (pt e en) com a instalação do Antigravity, o que ele lê de instruções (`AGENTS.md`, `GEMINI.md`, `.agents/rules`) e de skills (`.agents/skills`), e o modelo de issue "teste de agente" com a conferência da presença (#2, #174).
- "Manifestos ignorados" em Configurações do projeto e motivo curto no "Sem entrada no CHANGELOG" do card, que aparece no detalhe (migração 0025) (#4, SK-186).

### Changed

- Configurações › Uso mostra a fonte do Antigravity como indisponível: o `transcript.jsonl` não tem formato documentado e não traz o modelo nem a pasta de trabalho; do Antigravity, o Skyle mostra a presença e as chamadas do MCP, sem preço cadastrado (#2, #174).
- A presença lê também os campos em camelCase dos hooks (`hookEventName`, `conversationId`, `toolCall`), sem guardar prompt, argumentos nem o caminho do transcrito (#2, #174).
- README: os instaladores não têm assinatura de código; o `SHA256SUMS` confere se o arquivo baixado é o gerado pelo GitHub Actions, mas não substitui a assinatura (#173).

### Fixed

- Verificações do CHANGELOG sem avisos falsos, para qualquer projeto: os manifestos listados em "Manifestos ignorados" ficam fora da comparação de versões, e o aviso de um manifesto de subpasta que diverge tem o botão "Ignorar este manifesto"; seções mais antigas que a primeira tag aparecem recolhidas como histórico, sem aviso "sem tag"; com o prefixo de cards ligado, os cards anteriores a ele valem também como `#N`, e listas como `(#12, SK-24)` são lidas; a linha guardada no card é atualizada quando muda no arquivo e a entrada ainda cita o card; num branch fora do principal, a linha commitada aparece como "no branch <nome>, ainda não está no main" em vez de "aguardando commit" (#4, SK-186).

## [1.7.0] - 2026-12-03

### Added

- Primeira versão de código aberto: README em inglês e em português reescritos, com o trailer; `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md` e `ROADMAP.md`; modelos de issue (bug, ideia e relato de teste com outros agentes MCP) e de pull request.
- Prefixo dos cards por projeto (Configurações do projeto, migração 0024): com `SK`, commits e CHANGELOG citam `SK-24` em vez de `#24`, que num repositório público é a issue 24 do GitHub; `#24` deixa de ligar nesse projeto, os commits já ligados continuam, a sugestão de commit usa o prefixo e o `skyle_start` avisa o agente de como citar. Sem prefixo, nada muda.
- Convite para testar o Skyle com outros agentes MCP além do Claude Code e do Codex, com modelo de issue próprio para o relato.
- CI em `.github/workflows/ci.yml`: testes, pylint e bandit do backend, cabeçalho SPDX, verificação de dados pessoais com a lista vinda de um segredo do repositório (`--termos-env`) e busca de segredos com o gitleaks.
- `scripts/preparar_publico.py` gera a cópia pública numa pasta nova, sem histórico, sem documentos de decisão nem integrações locais de agentes, e roda os verificadores nela.
- Vídeo de lançamento em `video/` (Remotion, projeto separado, fora do build, do instalador e do contexto do Docker): a interface real do app roda dentro do vídeo no modo demonstração (dados fictícios), numa janela em perspectiva 3D sobre o céu noturno, com câmera que mergulha nas telas, tipografia cinética, rastros de luz dos agentes saindo de um terminal genérico, cortes na batida (`video/src/trilha.ts`), efeitos sonoros e trilha provisória gerados por síntese (`video/scripts/gerar-audio.mjs`) e transições suaves em sete variações alternadas, mais baixas que os efeitos de ação e sem abaixar a música, e volume normalizado em -14 LUFS (`video/scripts/normalizar.mjs`); o endereço do repositório fica fora do git (#172).

### Changed

- O atualizador e o link do código-fonte em Configurações › Sobre apontam para o repositório público `viniciusstawicki07/skyle`.
- O verificador de dados pessoais aceita o endereço do repositório oficial em qualquer arquivo.
- Guias sem referências a documentos internos de planejamento.

### Fixed

- `THIRD-PARTY-NOTICES.md` inclui o uvloop, que a imagem Docker (Linux) leva pelo `uvicorn[standard]`; a conferência de licenças passava no Windows e falhava no CI.
- O gitleaks do CI ignora só os tokens fictícios dos testes (`.gitleaks.toml`).
- Desktop no Windows: o Skyle não regrava mais a entrada de início com o sistema (`HKCU\...\CurrentVersion\Run`) a cada abertura, só quando o caminho do executável muda. O registro dos avisos e o ícone dos avisos também só são escritos quando faltam ou mudaram. Gravar a própria entrada de início logo ao abrir é o padrão que antivírus por comportamento tratam como cavalo de Troia, e o Kaspersky removeu o app instalado por isso.

## [1.6.0] - 2026-11-25

### Added

- Regras de teste no `AGENTS.md`: medições e testes do desktop só numa cópia de teste (pasta de dados temporária e porta diferente de 8420), processos e janelas achados pelo PID da cópia, depuração do WebView2 em `127.0.0.1` numa porta aleatória fechada no fim, nada de PowerShell nos roteiros e dados de estresse sintéticos, gerados por script (#146).
- Configurações › Sobre mostra a licença (GNU AGPL v3 ou posterior), os links do texto da licença, de "Nome e logo" e das licenças de terceiros, e o link do código-fonte desta versão (a tag no repositório público oficial; sem ele, um aviso). `LICENSE`, `TRADEMARKS.md` e `THIRD-PARTY-NOTICES.md` são servidos sem token ao lado do README e vão no instalador e na imagem Docker (#147).
- `TRADEMARKS.md`: o nome "Skyle" e a logo pertencem ao titular do projeto e não estão na licença; forks distribuídos usam outro nome e outra logo, e citar ou descrever o projeto é livre (#147).
- Cabeçalho `SPDX-License-Identifier: AGPL-3.0-or-later` em todos os arquivos de código do backend, do frontend e dos scripts, com o verificador `scripts/verificar_spdx.py` (`--corrigir` acrescenta onde falta); o `IlhaPaleta.css` gerado já sai com o cabeçalho (#147).
- `THIRD-PARTY-NOTICES.md` com a licença e o texto de licença de cada componente que vai no instalador e na imagem Docker (pacotes Python, pacotes de produção da interface, fontes, CPython, bootloader do PyInstaller, OpenSSL, SQLite, libffi, runtime do Visual C++ e DLLs do WebView2), gerado por `scripts/licencas_terceiros.py --gerar`. Sem `--gerar`, o script e o teste `test_licencas.py` falham quando entra uma dependência sem licença conhecida, com licença fora da lista de compatíveis com a AGPL-3.0 ou fora dos avisos (#148).

- Testes de segurança (`test_seguranca.py`): Host estranho em toda rota, CORS, token em todas as rotas da API e no MCP, comparação em tempo constante, corpo grande com e sem tamanho declarado, número e texto fora do intervalo, tipo real dos anexos, caminhos perigosos e links simbólicos no zip do backup, zip bomba e caminhos fora da raiz nas pastas (#152).
- Testes com entradas geradas pelo Hypothesis (`test_robustez.py`) nas sete ferramentas do MCP e em todas as rotas da API que recebem corpo: nenhum 500, traceback ou exceção, e todo erro numa linha. `hypothesis` e `pip-audit` entram nas dependências de desenvolvimento (#153).
- `scripts/estresse.py`: `gerar` cria uma pasta de dados sintética (50 projetos, 10 mil cards, 100 mil eventos, anexos e transcritos do Claude Code somando os GB pedidos), `medir` cronometra as chamadas de cada tela (Início, Kanban, Revisar, Atividade, Estatísticas, busca e Ctrl+K) e `mcp` põe Claude e Codex chamando `skyle_start`, `skyle_passo` e `skyle_done` ao mesmo tempo, conferindo locks, perdas e duplicações no banco (#149).
- `scripts/soak.py`: teste de longa duração do executável numa cópia de teste (pasta temporária, porta livre diferente da 8420, achado pelo PID), com agentes, hooks, telas e transcritos simulados, CPU, memória, handles e threads gravados a cada minuto num CSV e o veredito de vazamento pela tendência da segunda metade. Por padrão apaga os cards entregues a cada rodada (dados estáveis; `--acumular` deixa crescer) e desliga os avisos nativos da cópia (`--com-avisos` liga), para não mostrar toasts na tela nem mexer no registro dos avisos, que é o mesmo do Skyle instalado (#150).
- `scripts/bancos_de_exemplo.py` gera bancos no formato de cada versão (1.0.0 a 1.5.0) rodando o código daquela tag com dados sintéticos; `test_migracao_versoes.py` migra cada um para a atual, no modo servidor e no desktop, e confere `integrity_check`, `foreign_key_check`, projetos, cards, anexo e cards dos agentes (#151).
- `test_falhas_no_meio.py` mata o processo (kill) no meio de gravações, de uma migração e de um backup, em vários momentos e nos dois modos: o banco continua íntegro, nada some nem duplica, o Skyle abre sozinho e termina a migração, e nenhum pacote pela metade aparece com o nome final. `test_backup_ciclo.py` faz a ida e volta completa nos três modos de segredos (sem, criptografado e incluídos), pela lista e pelo envio, e confere tabela por tabela e anexo por anexo (#151).

### Changed

- Licença trocada de MIT para **AGPL-3.0-or-later**: `LICENSE` com o texto oficial da FSF e o aviso de copyright do titular, campo `license` no `pyproject.toml` e no `package.json`, selos e seção de licença nos dois READMEs. As versões até a 1.5.0 continuam valendo sob a MIT (#147).
- O verificador de dados pessoais aceita o nome do titular só nos avisos de copyright e de marca (`LICENSE`, `TRADEMARKS.md`, READMEs e `THIRD-PARTY-NOTICES.md`), lido da linha de copyright do `LICENSE`; partes soltas do nome continuam barradas no resto do repositório (#147).
- Instalador: o pystray (LGPL-3.0) vai como arquivos `.py` soltos em `_internal/pystray/`, que dá para trocar por outra versão, em vez de compilado dentro do arquivo do PyInstaller (#148).

### Fixed

- Desempenho com muitos dados (banco sintético com 50 projetos, 10 mil cards, 100 mil eventos e 200 mil trechos de uso): a lista de projetos carregava todos os cards de cada projeto, com a checklist, só para pintar a ilha (309 ms → 42 ms num workspace); o Kanban perguntava os agentes de cada card filtrando o uso por agente, e o SQLite lia o uso inteiro (363 ms → 33 ms); as Estatísticas gerais de 30 dias recortavam os trechos de tempo pelo índice por agente, lendo todo o histórico (1,3 s → 0,25 s), e as conclusões do período liam todos os eventos de cada projeto, agora com o índice `ix_evento_projeto_tipo_em` da migração `0023` (290 ms → 25 ms nessa consulta). Com 1 milhão de mensagens e 1,6 milhão de trechos, a mesma migração cria índices de uso por projeto e data e por duração do trecho, e os recortes de período ganharam um limite de baixo (o trecho mais longo gravado): Estatísticas do projeto em 30 dias de 3,9 s para 0,14 s e as gerais de um workspace de 5,4 s para 1,3 s (#149, #165, #166).
- Coleta de uso cinco vezes mais rápida: cada lote de mensagens e trechos virava um INSERT com milhares de parâmetros, compilado de novo a cada vez; agora o comando é compilado uma vez e recebe a lista. A primeira leitura de 1,5 GB de transcritos passava de uma hora e meia (#149, #167).
- Backup interrompido (processo morto no meio) deixava para sempre a pasta `skyle-backup-*` com a cópia inteira do banco no destino; uma restauração interrompida deixava `.restauracao/`. O Skyle apaga essas sobras na partida (#151, #163).
- Migração interrompida (processo morto no meio) podia deixar tabelas novas sem a revisão nova, porque no SQLite o DDL não fica numa transação só; a migração seguinte falhava sempre e o Skyle não abria. Antes de migrar, o Skyle grava `migracao-em-andamento.json` apontando a cópia de antes; achando o arquivo na partida, volta o banco a essa cópia (tirando o `-wal` e o `-shm` da metade) e migra de novo. A volta à cópia depois de uma falha também passa a tirar o `-wal` e o `-shm` (#151, #169).
- Desktop no Windows: cada aviso nativo criava um notificador novo e deixava o evento de clique preso, e os handles do processo subiam cerca de 180 por hora com avisos frequentes; agora o notificador é um só e o evento dos toasts descartados é solto (#150, #170).
- Desktop: aberto logo depois de o processo anterior morrer, o banco em WAL podia falhar com "disk I/O error" no Windows por alguns instantes; a partida espera até 5 s em vez de desistir (#151, #164).
- MCP: argumento de tipo errado devolvia o erro do pydantic em inglês, em várias linhas e com link; agora é `erro: card: precisa ser um número inteiro`, numa linha. Ferramenta desconhecida lista as que existem (#153, #157).
- MCP: número de card ou de passo acima do inteiro do SQLite e texto com surrogate solto davam "Error executing tool"; um título de 100 mil caracteres ou com NUL era aceito. Agora cada entrada tem limite (título 200, resumo e próximo 2000, listas 20 itens de até 500) e caractere inválido é recusado com uma mensagem clara (#153, #158).
- MCP e API: um slug com quebra de linha aparecia no meio da mensagem de erro (`projeto \n não existe`); toda mensagem de erro sai numa linha, cortada em 300 caracteres (#153, #159).
- API: erro de validação vira `{"detail": "campo: motivo"}` numa linha, em português; número grande demais num caminho (`/api/cards/9999…`) e texto com surrogate respondem 422 em vez de 500; um erro inesperado responde 500 em JSON, sem traceback, com os detalhes no log (#153, #160).

### Security

- O servidor recusa com 421 toda requisição cujo cabeçalho Host não seja `127.0.0.1:<porta>` ou `localhost:<porta>`, inclusive na interface, no `/health` e no MCP (proteção contra DNS rebinding). No Docker, uma porta publicada diferente da 8420 vai em `SKYLE_PORTA_PUBLICA`; o servidor do Vite manda o Host do backend (`changeOrigin`) (#152).
- Limite do corpo de cada requisição, conferido pelo Content-Length e pelos bytes recebidos: 2 MB no geral, 11 MB nos anexos, 32 MB nos hooks de presença e 1 GB no envio de backup; acima disso, 413. Campos de texto da API aceitam até 20 mil caracteres e as listas têm tamanho máximo (#152).
- Anexos: além da assinatura, o Pillow abre a imagem inteira e confere o formato; um arquivo que só começa como PNG ou JPEG é recusado com 415 (#152, #161).
- Restauração de backup mais rígida: nome de anexo só com letras, números, ponto, hífen e sublinhado, sem nomes de dispositivo do Windows (`CON`, `NUL`, `COM1`...), item do manifesto que não é objeto recusado, e limites de quantidade e de tamanho descompactado conferidos antes de ler o zip (zip bomba) (#152, #162).
- `opentelemetry-api` (dependência do `mcp`) pelo menos na 1.45.2, que corrige o CVE-2026-126360 apontado pelo `pip-audit`; `npm audit fix` atualizou as dependências de desenvolvimento da interface (ESLint, typescript-eslint, undici e zod) e o `npm audit` não acha mais nada (#152, #168).

## [1.5.0] - 2026-11-25

### Added

- Mockups da tela Revisar refeita e dos cartões do Kanban com marco, quem trabalhou e horário, em `docs/mockup/conforto/`.
- Revisar: Reabrir abre, dentro da folha, os motivos rápidos Não funciona, Visual quebrado, Faltou parte do pedido e Erro no console, que dá para marcar junto com o texto; os dois vão para o card e o agente lê no `skyle_start` e no `skyle_card`. Toda ação (concluir, reabrir e "Concluir os N") mostra um aviso com Desfazer por alguns segundos, que devolve os cards para "Em testes" com a data de antes, sem motivo, sem contar a reabertura e sem os eventos da ação, pela rota nova `POST /api/projetos/{slug}/desfazer-revisao`. A fila da API traz o marco, todos os commits ligados e os anexos de cada card (#138).
- Cartões do Kanban: o marco aparece no cabeçalho do cartão expandido e no rodapé do recolhido, junto com quem trabalhou (iniciais na cor de cada um, com o nome no tooltip) e o horário relativo; no expandido, "Criado por" e "Trabalharam" ficam numa linha só, com o horário (#139).
- Backup leva as pastas de Configurações › Pastas como sugestão (no Docker, a pasta raiz e a dos backups com o caminho do computador). Na importação e na restauração pelo desktop, o Skyle mostra só as que existem neste computador e mudariam algo, e pergunta antes de usar; com "Usar estas pastas", grava e reinicia o servidor. Pacotes antigos, sem a sugestão, continuam valendo (#124).
- Tela Revisar: "Concluir os N" com mais de 5 cards pergunta antes de concluir, além do aviso com Desfazer (#144).

### Changed

- Tela Revisar refeita: cabeçalho com quantos cards esperam e "Revisados hoje" com uma barra fina; fila de largura fixa com rolagem própria, grupo por projeto com a contagem e "Concluir os N" (sem a pergunta de antes, já que dá para desfazer), e cada item em duas linhas (título com até duas linhas; número, agente e idade, em laranja só acima de 7 dias) com o estado pendente, concluído ou reaberto; folha de leitura de até 780 px com projeto e marco, título, tipo, agente, "em testes há N", resumo, "Como testar" (ou um aviso discreto quando o card não tem passos), "No CHANGELOG" em lista com a categoria de cada entrada (separando as que vêm juntas na mesma linha) e "Commits e anexos" com as miniaturas; barra de ações fixa no rodapé da folha; fila vazia com a ilha do projeto e "Tudo revisado"; no celular, a fila vira a lista e a folha abre por cima, com Voltar (#138).
- Avatares dos agentes continuam com as iniciais: as regras de marca da Anthropic e da OpenAI só permitem usar os logos com autorização prévia; o levantamento, com os links, está em `docs/RELATORIO-FASE25.md` (#140).
- Animações mais leves: as cores das ilhas vêm de uma paleta já calculada para a noite e para a ilha fria (tokens `--sk-ilha-c-*`, gerados de `src/util/paletaIlha.ts`), no lugar do `filter` CSS no elemento animado; cada peça animada das ilhas fica numa camada HTML que só anima transform e opacity; as nuvens do céu andam com transform em vez de `left`. As animações contínuas param com a página escondida, com o mapa fora da tela e depois de um minuto sem mouse, toque ou teclado na janela, e voltam de onde pararam. No executável, com cinco ilhas no escuro, a CPU caiu de 98% para 35% de um núcleo com tudo animando e de 102% para 7% com a janela parada há um minuto; o que sobra animando é o custo fixo do WebView2 a 60 quadros por segundo (#141).
- Desktop no Windows: fechar a janela destrói o navegador embutido em vez de só escondê-lo; a bandeja, a segunda instância e o clique num aviso criam outro, já na tela pedida. Com a janela fechada, o Skyle cai de 781 MB para 257 MB e de 100% para 0,3% de CPU, e o servidor, o MCP, os hooks e os avisos seguem rodando. Aberto pelo início com o sistema (`--minimizado`), não cria janela até ser chamado. No macOS e no Linux, fechar continua escondendo (#142).
- Banco do desktop em modo WAL (`synchronous=NORMAL`): as leituras não esperam a coleta de uso gravar e o SQLite não cria nem apaga um journal a cada gravação. A restauração tira o `-wal` e o `-shm` do banco antigo antes de trocar. No Docker o modo continua o padrão (#143).

### Fixed

- Desktop: depois de atualizar, a janela podia abrir a interface da versão anterior e ficar cinza ao trocar de tela, porque o WebView2 reaproveitava o `index.html` antigo. O `index.html` passa a ir com `Cache-Control: no-cache` (os arquivos de `/assets` ficam guardados), e a interface recarrega uma vez sozinha se faltar um arquivo da versão anterior (#137).
- Estatísticas gerais lentas no Windows: o resumo diário somava os trechos de tempo recortando a tabela inteira uma vez por dia; agora os dias inteiros vêm do agregado diário e só o começo e o fim do período recortam trechos, com o mesmo resultado. No executável, com uma cópia dos dados, 30 dias de um workspace caíram de 1,87 s para 0,36 s e "Desde o início" de 1,07 s para 0,54 s, somado ao modo WAL abaixo (#143).

## [1.4.0] - 2026-11-24

### Added

- Mockups da etapa de conforto em `docs/mockup/conforto/`: Início, Revisar, Visão geral do projeto, Atividade e Estatísticas, Notificações e ilhas com tipos, variantes e animações.
- Tela Revisar, com item na barra lateral e a contagem: fila única dos cards em testes do workspace, do mais antigo para o mais novo, agrupada por projeto e com destaque para os que esperam há mais de 7 dias; um card por vez com tipo, projeto, agente, tempo em testes, resumo, "Como testar", linha do CHANGELOG e commit ligado; Concluir, Reabrir e Pular pelos atalhos C, R e seta para a direita, que só valem nessa tela e nunca com um campo de texto em foco; Reabrir pede o motivo, que vai para o card e aparece para o agente no `skyle_start` e no `skyle_card`; "Concluir os N" por projeto, com confirmação que diz quantos cards e de qual projeto (#126).
- "Como testar" no MCP: o `skyle_done` aceita `testar`, uma lista opcional de até 5 passos curtos, guardada no card e devolvida pelo `skyle_card`; sem o parâmetro, a tela Revisar mostra só o resumo. O bloco do `AGENTS.md` e o modelo `stawix-pipeline` pedem os passos de teste (#127).
- Início: alternância Mapa ou Lista, lembrada no navegador; "Aguardando você" agrupado por projeto, com a contagem, o selo "há N dias" acima de 7 dias e o botão "Revisar os N cards"; cartão "Esta semana" com os cards concluídos e a variação contra a semana anterior, o tempo dos agentes, o custo equivalente e as versões publicadas (#128).
- Visão geral do projeto: com a tag da versão de um marco aberto, a sugestão "A tag vX já existe. Fechar o marco?", com "Fechar o marco" e "Agora não" (que vale até a próxima tag); a barra do marco conta os cards em testes como progresso parcial listrado e mostra concluídos, em testes e a fazer (#129).
- Atividade: as mudanças do selo do CHANGELOG ficam ocultas por padrão, com uma chave para mostrar e o total oculto da semana (a mudança para vermelho sempre aparece); a chave "Agrupar por card", ligada por padrão, junta criado, andamento, testes e commit do mesmo card numa linha (#130).
- Ilhas: tipos de projeto infra (data center com antena) e jogo (castelo com bandeira), escolhidos no cadastro, nas Configurações do projeto e nos componentes e reconhecidos na detecção da pasta (Godot, Unity, Unreal, pygame, Phaser, Terraform, Pulumi, Ansible e AWS CDK); três variantes (pinheiros, árvores redondas com moinho e casinha com chaminé e plantação), com a padrão tirada de forma estável do id do projeto e a escolha em Configurações do projeto, gravada pela migração `0022`. A arte dos tipos antigos continua a mesma (#132).
- Ilhas animadas só em CSS, com transform e opacity: cachoeira, pássaros, guindaste, moinho, fumaça, janelas acesas à noite, LEDs, bandeira, nuvens e farol pulsando; faíscas na cor do agente (Claude laranja, Codex azul) enquanto ele trabalha no projeto, pela presença que já existe. "Reduzir movimento" do sistema desliga tudo, e a chave "Animações" em Configurações › Aparência faz o mesmo, lembrada no navegador (#133).
- Configurações › Notificações, só no desktop (no Docker a seção explica que é recurso do aplicativo desktop): chave geral que desliga tudo; chaves por tipo (card em testes, bug aberto ou corrigido, versão publicada, alertas de CHANGELOG vermelho, backup com falha ou insight de alerta, e resumo da semana na segunda, desligado por padrão); horário de silêncio que segura os avisos e os entrega juntos no fim; silêncio com a janela do Skyle em foco; escolha de workspaces; avisos próximos agrupados num só, sem repetir o mesmo evento; e o botão "Enviar um aviso de teste". Os avisos levam só título, projeto e agente, nunca conteúdo de conversa (#134).
- Avisos nativos pela API de cada sistema, isolada em `skyle.desktop.plataforma`: toast do Windows (WinRT) com os botões Revisar, que abre a tela Revisar, e Dispensar; Central de Notificações no macOS e `notify-send` no Linux. O ícone da bandeja mostra a contagem de cards esperando teste, mesmo com os avisos desligados (#135).

### Changed

- Desktop: dependências `winrt-*` (só no Windows) no extra `desktop` e no empacotamento, para o toast nativo com botões (#135).
- Mockups de conforto em `docs/mockup/conforto/` usam nomes de projeto fictícios, e o verificador de dados pessoais volta a passar.
- Cópias da skill `stawix-pipeline` sincronizadas com o repositório agent-skills: `skyle_done` passa a receber `testar`.
- ESCOPO: a sincronização entre dispositivos e as notificações pelo Telegram foram descartadas, o hook de fim de sessão saiu da etapa Conforto e o Conforto passa a ter as fases 23 e 24, preparando a 1.4.0 (#125).
- Início sem os cartões "Seus projetos", que repetiam o mapa; o mapa de ilhas não mudou (#128).
- Visão geral do projeto: os contadores das colunas viram uma linha só, com "em testes" em destaque e levando à tela Revisar; o selo da aba Kanban conta só os cards ativos (a fazer, em andamento e em testes) (#129).
- Estatísticas: linhas sem dado somem; os modelos sem preço viram uma linha de aviso com o link para Configurações › Preços; comparações com amostra pequena demais (Claude × Codex e modelos) viram uma frase só, em vez de linhas com "—" (#131).

## [1.3.1] - 2026-11-19

### Fixed

- No desktop do Windows, as chamadas do git (varredura dos projetos a cada minuto) abriam uma janela do cmd por vez; agora rodam sem janela (#123).
- Workflow dos instaladores repete os downloads do apt no Linux, para uma falha passageira dos espelhos do Ubuntu não derrubar o build do AppImage (#118).

## [1.3.0] - 2026-11-19

### Added

- Versão desktop no Windows: janela pywebview com a interface compilada e o servidor FastAPI/MCP no mesmo processo em 127.0.0.1:8420, ícone na bandeja (Abrir, Iniciar com o sistema sem administrador e Sair), fechar só esconde, instância única, aviso claro de porta ocupada sem trocar de porta, aviso do WebView2 com o link oficial e empacotamento PyInstaller em modo pasta, com o Nuitka documentado como alternativa (#114).
- Dados do desktop na pasta do usuário do sistema (platformdirs), mostrada em Configurações › Sobre; pasta raiz, fontes de uso e pasta de backup escolhidas em Configurações › Pastas com caminhos nativos e reinício do servidor sem fechar o app; o Docker continua lendo o `.env`, com a diferença entre os modos isolada em `Ambiente.carregar` (#113).
- Migração do Docker para o desktop: no primeiro início sem dados, importar um backup do Skyle (formato 1) preservando o token de acesso, ou pedindo o token antigo quando o pacote veio sem os segredos; resumo da importação, passos para desligar o container sem apagar o volume e guia `docs/guia/desktop.md` em português e inglês (#115).
- Opção "Desde o início" no período das estatísticas gerais e do projeto, do primeiro registro até agora, sem o limite de 366 dias (#108).
- Desktop no macOS e no Linux: mesma janela, bandeja, instância única e aviso de porta; início com o sistema por LaunchAgent e `~/.config/autostart` apontando para o executável instalado (no Linux, o AppImage); backend do pywebview de cada sistema (WebView2, Cocoa, GTK ou Qt) com mensagem clara quando falta WebView2, GTK/WebKitGTK ou sessão gráfica; as diferenças entre sistemas ficam isoladas em `skyle.desktop.plataforma` (#117).
- Instaladores pelo GitHub Actions: o workflow `desktop.yml`, disparado pela tag do projeto, gera o instalador do Windows (Inno Setup, por usuário, sem administrador, em `%LOCALAPPDATA%\Programs\Skyle`), o `.dmg` do macOS e o AppImage do Linux, e publica a Release com o resumo da seção do CHANGELOG e o `SHA256SUMS`; em pull request, só valida o build. Instalar, atualizar e desinstalar nunca apagam a pasta de dados, e a desinstalação pergunta, com "manter" como padrão (#118).
- Atualizador: verificação diária da release mais recente pela API pública do GitHub, sem token, com cache, ETag e respeito ao limite; desligável em Configurações › Atualizações, com canal estável por padrão, pré-releases opcionais e repositório configurável ("verificação de atualização indisponível" enquanto o repositório oficial não for público). Aviso no painel e na bandeja com a versão e o resumo do CHANGELOG; o botão "Atualizar" baixa o instalador da plataforma só de `github.com`, `objects.githubusercontent.com` e `release-assets.githubusercontent.com`, confere o SHA-256 com o `SHA256SUMS` da release (se não conferir, apaga e avisa), faz um backup, fecha o Skyle, instala em modo silencioso e reabre. No macOS abre o `.dmg` conferido com instruções; no Docker, o aviso mostra os comandos de atualização da imagem (#119).
- Migrações seguras: com migração pendente, o Skyle faz um backup antes de migrar; se a migração falhar, o banco volta à cópia de antes, o servidor não abre em estado parcial e o desktop mostra como restaurar o backup. "Sobre" mostra também a última verificação de atualização e o link da release (#120).

### Changed

- Versão 1.3.0 fechada com a versão desktop, segunda etapa da v2, concluída (a assinatura de código fica para a Publicação); manifestos e selos dos READMEs atualizados (#122).
- `/health` informa o modo (`servidor` ou `desktop`); restaurar ou importar um backup acerta as pastas dos projetos para o modo atual, de `/projetos/...` para o caminho nativo e de volta (#113, #115).
- Na janela do desktop, "Sair deste navegador" fica escondido, porque o aplicativo entrega o token; trocar o token continua em Configurações › Token de acesso › Gerar novo token (#121).
- Guia `docs/guia/desktop.md` (pt e en) com requisitos dos três sistemas, instalação, migração do Docker usando o instalador, atualizações, migrações seguras e desinstalação; comando do Nuitka corrigido (migrações com `--include-raw-dir`) e comparação com o PyInstaller no relatório da fase 22 (#116, #121).

## [1.2.0] - 2026-11-05

### Changed

- Versão 1.2.0 fechada com a Generalização, primeira etapa da v2, concluída; manifestos e selos dos READMEs atualizados (#112).
- Mensagens completas com plurais ICU, parâmetros e chaves semânticas estáveis por tela; migração automática preserva traduções e o guia explica novos idiomas (#109).

- O escopo da 1.2.0 reúne a Generalização; notificações pelo Telegram ficam em espera para uma versão posterior, sem previsão (#99).
- ai-memory opcional globalmente e por projeto, sem avisos ou arquivos exigidos quando desligado; instalações existentes preservam a detecção e o histórico (#100).
- Bloco padrão do AGENTS.md genérico; Stawix Pipeline acompanha o pacote como modelo opcional por projeto, preservando blocos existentes sem regravação (#101).
- Exemplos, testes, mockups e documentação atual usam dados fictícios (#103).

### Added

- README principal em inglês com versão pt-BR ao lado e guias bilíngues, incluindo instalação dos hooks nos três sistemas e testes no WSL (#107).
- Interface com catálogos pt-BR/en, detecção pelo navegador, escolha persistida em Aparência e formatação Intl; testes de paridade, parâmetros e novos textos fixos preservam os contratos da API e do MCP (#106).
- Hooks de presença POSIX para macOS/Linux/WSL com envio binário, timeout curto e falha silenciosa; instalador com simulação, mesclagem idempotente e backup, e testes em CI Ubuntu/macOS (#105).
- Cadastro de agentes pelo nome para uso do MCP autenticado; Claude Code e Codex vêm prontos, e a interface informa que presença e coleta de uso continuam exclusivas deles (#102).
- Verificação de dados pessoais com lista local ignorada pelo Git e pelo Docker e arquivo `.example`; termos detectados, lista ausente ou inválida fazem o script falhar (#103).

### Removed

- Envio de artefatos de release descartado do escopo de notificações (#99).

### Fixed

- Catálogos pt-BR/en sem as 231 chaves órfãs de cada idioma; o verificador reprova mensagens sem uso e referências ausentes, preservando mapas de tradução dinâmicos (#112).
- Aparência separa Tema e Idioma em cartões acessíveis com aplicação imediata, foco e setas; grade e fundo alinhados, e listas dos selects nativos acompanham o tema escuro (#111).

- Hook POSIX lê a autorização pelo descritor de configuração do curl, sem expor o token em argumentos ou no ambiente do subprocesso, preservando stdin binário e falha silenciosa (#110).

- “Agentes via MCP” fica imediatamente abaixo de Configurações, com rolagem própria da lista de projetos para permanecer visível em páginas longas (#98).
- Teste de backup com escritas concorrentes confere cada snapshot antes da retenção do próximo pacote, eliminando a dependência de três backups ocorrerem no mesmo segundo (#107).
- Arquivos de integração local gerados por ferramentas externas restaurados byte a byte à versão anterior à Fase 19, com ownership preservado; o verificador de dados pessoais ignora a lista explícita desses arquivos com aviso, e a Publicação prevê excluí-los do repositório público, com `.gitignore` e exemplos neutros (#104; corrige #99 e #103).

## [1.1.0] - 2026-10-30

### Added

- Resumo visual das Estatísticas com frases por regras, tendências diárias, duelo de agentes, modelos, esforço por projeto e ritmo de oito semanas (#94)
- API de estatísticas gerais agrega benchmarks, ritmo de entrega e saúde da instalação com consultas otimizadas por agregados diários (#89)
- Página Estatísticas reúne totais e comparativos por workspace ou instalação Skyle, com drilldowns, filtros e exportação CSV/ZIP (#90)
- Demonstração determinística multiworkspace das Estatísticas, guia de uso e capturas nos temas claro e escuro (#91)

### Changed

- Versão 1.1.0 fechada com as estatísticas gerais e os modos Resumo visual e Análise detalhada (#97)
- Estatísticas recebe revisão para celular, rótulos acessíveis, contraste nos dois temas, estados sem dados, guia e capturas dos modos Resumo visual e Análise detalhada (#96)
- Análise detalhada das Estatísticas organiza tokens e custo, tempo, entrega e saúde em abas com contador, filtro, CSV e tabelas ordenáveis; inclui ferramentas lentas e ciclo por projeto (#95)
- Estatísticas separa Resumo visual e Análise detalhada, com endereço próprio, modo lembrado e filtros compartilhados (#93)
- Inicialização e janelas das estatísticas gerais reduzem pausas de GC e custo de compilação SQL (#89)
- Página Estatísticas ganha hierarquia: 4 indicadores em destaque, tokens em barra empilhada, variação com seta e cor, navegação por seções, detalhe em painel lateral, tabelas sem pílulas e com linhas vazias ocultas; Atividade ganha ícone próprio no menu (#92)

## [1.0.0] - 2026-10-29

### Added

- Opções para recolher e expandir cards do Kanban individualmente ou em grupo, com todos expandidos por padrão (#86)
- Usuário pode escolher o marco atual; os demais abertos ficam como planejados, novos marcos preservam a seleção e concluir o atual avança ao próximo (#82)
- Usuário pode excluir cards de qualquer autoria com confirmação; o histórico permanece sem vínculo e a demonstração acompanha o fluxo (#81)
- Configurações › Backup lista cópias SQLite antigas de desenvolvimento e permite removê-las somente após confirmar a lista exibida (#77)
- Participantes do card derivados do histórico de eventos e uso; a autoria continua separada de quem trabalhou (#78)
- Backup local: pacote `.zip` versionado (formato 1, documentado em `docs/guia/backup.md`) com o banco copiado por `VACUUM INTO` e conferido por `PRAGMA integrity_check`, os anexos e um `manifest.json` (versão do Skyle e do schema, data, contagens, sha256 de cada arquivo e modo de segredos). Três modos de segredos: excluir (padrão; ao restaurar, valem os desta máquina), criptografar o pacote inteiro com senha (AES-256-GCM, chave por scrypt, biblioteca `cryptography`) ou incluir sem criptografia, com aviso. Backup diário no horário escolhido e na inicialização quando o último tem mais de 24 h, com retenção de 7 diários, 4 semanais e 6 mensais que nunca apaga o único backup válido. Destino pela variável `SKYLE_PASTA_BACKUP` do `.env` (montada em `/backups`; sem ela, `/data/backups` com aviso), atrás de uma interface simples para a versão desktop. `Configurações › Backup` mostra o último backup, "Fazer agora", o modo, o horário, o destino e os pacotes com download e restauração; um chip discreto na home avisa quando o último falhou ou tem mais de 48 h. Restauração pela tela (da lista ou enviando um `.zip`) e pela CLI (`skyle backup`, `skyle restaurar <arquivo>`): confere manifesto, sha256, integridade e senha, recusa schema mais novo, migra schema mais antigo, faz antes um backup do estado atual, troca banco e anexos de uma vez, reinicia as tarefas de fundo e registra o evento "Backup restaurado". Novo `.env.example`; `cryptography` entra nas dependências (#71)
- Arquivo `LICENSE` com a licença MIT, titular Stawix Tech, 2026 (#72)
- Guias de uso em `docs/guia/` (instalação, agentes, configuração, privacidade e desenvolvimento), com o conteúdo técnico do README antigo revisado para Windows, macOS e Linux e sem caminhos ou nomes pessoais; banner do README em SVG claro e escuro (`docs/marca/readme/`, com o nome em contornos) e capturas da demonstração nos dois temas (`docs/imagens/`) (#73)

### Changed

- Versão 1.0.0 fechada após uso real de 19 a 29/10/2026 com 18 cards; backup local e licença MIT concluem o marco, e 1.1.0 é a próxima versão prevista para estatísticas gerais (#88)
- Seletores de marcos no Kanban e no detalhe dos cards exibem a versão-alvo junto ao nome quando há uma versão cadastrada (#87)
- Na tela inicial, o painel "Aguardando você" aparece primeiro, seguido por Atividade e Insights da semana (#85)
- Escopo: versão 1.2.0 com notificações pelo Telegram e envio dos artefatos de release.
- Escopo: versão 1.1.0 com a página de estatísticas gerais do workspace e do Skyle (totais, comparações, benchmarks e ritmo de entrega).
- Configurações reorganizadas em seções com rotas próprias, navegação por grupos, salvamento único por seção e confirmação para descartar rascunhos; GitHub e GitLab têm páginas separadas, e Preços foi separado de Fontes de uso (#75)
- Skill `stawix-pipeline` sincronizada com o repositório agent-skills: formato de tag por projeto, tarefas em vários repositórios e selo de versão do README ao fechar versão.
- Modo demonstração com uso fictício e determinístico (tokens por dia e por tipo, tempo das tarefas, benchmark Claude × Codex, insights e tokens da semana na home), para a aba Estatísticas da demo bater com o README; as capturas do README foram refeitas com a demo, sem trocar respostas. README: selo de versão conferido (0.11.0), "Para rodar em modo de desenvolvimento, veja o guia" no início rápido, a etapa 5 "Conforto" no roteiro, o backup nos recursos e na privacidade, e o banner escuro com a água da cachoeira clara e um brilho suave. A skill `stawix-pipeline` (nas três cópias) passa a atualizar o selo de versão do README ao fechar uma versão (#74)
- ESCOPO e AGENTS.md com o princípio "feito para qualquer pessoa" (Windows, macOS e Linux; o que é de um usuário vai para configuração; ai-memory e skills de pipeline são opcionais). O roteiro ganha o marco 1.0.0 (uso real, backup local e licença MIT) e a v2 em cinco etapas: generalização, versão desktop, sincronização entre dispositivos, publicação e conforto, com os riscos novos (#70)
- README novo, com a identidade visual do Skyle: banner que acompanha o tema do GitHub, selos, galeria de telas, recursos, diagrama "como funciona", ferramentas MCP, início rápido com Docker, privacidade, roteiro e créditos; o detalhe técnico foi para os guias de `docs/guia/` (#73)

### Removed

- A tela de início deixa de mostrar os tokens dos últimos 7 dias acima dos projetos; esses números passam para a futura página Estatísticas (#83)

### Fixed

- Agentes leem os cards pelo MCP sem abrir a interface ou a API: `skyle_start` num card existente devolve tipo, título, descrição (até 1.500 caracteres), checklist e número de anexos; as novas ferramentas `skyle_card` (leitura completa, sem evento no histórico) e `skyle_anexo` (print como imagem do MCP, reduzido com o Pillow, que entra nas dependências) completam a leitura; `next_bug` passa a trazer esperado, obtido e anexos; a skill `stawix-pipeline` (nas três cópias) orienta o uso (#84)
- Na Home, os cartões de projetos alinham nome, descrição, progresso e etiquetas; textos longos quebram linha sem perder conteúdo (#79)
- A aba Atividade volta a receber eventos ao vivo porque a consulta incremental respeita o limite aceito pela API (#76)
- Hooks de presença sem `PreToolUse`: o `PostToolUse` basta para a presença e cada evento custa uma partida do PowerShell. Os passos de ferramenta da página de sessão e dos insights passam a vir do `PostToolUse`, o que também evita passo em dobro em instalações antigas. O POST vai direto pelo socket, porque o `HttpWebRequest` custava ~400 ms, e espera no máximo 150 ms pela conexão; o hook leva ~0,5 s com o Skyle ligado ou desligado (#80)
- `scripts/test-skyle-presenca.ps1` (Windows PowerShell 5.1, sem exigir o PowerShell 7 nem o Node) testa o caminho real: o instalador, o comando como o Claude Code executa (processo sem shell, com `args`) e a linha do Codex em `bash -c` (Git Bash), `cmd /c` e `powershell -Command`, com stdin hostil (`->`, `>`, `<`, `&`, `|`, `^`, `%PATH%`, `$(whoami)`, aspas, acentos e linhas soltas), conferindo que nada é executado, que nenhum arquivo surge na pasta atual e que o JSON chega intacto; um caso de controle mostra o formato antigo criando arquivos. Também roda no pytest (`tests/test_hook_presenca.py`, só no Windows) (#80)

### Security

- Hook de presença no Windows executava o texto das conversas como comandos: a linha `cmd.exe /d /c ""...\skyle-presenca.cmd" claude"` gerada pelo instalador e pelo "Copiar configuração" passava pelo Git Bash do Claude Code, que transforma `/d` e `/c` em caminhos e come as barras invertidas; o cmd abria em modo interativo e lia o JSON do hook no stdin como comandos, criando arquivos vazios com nomes tirados das conversas (`tuple[float`, `cliente`) e podendo rodar o que viesse depois de um `&`. O hook agora é `scripts/skyle-presenca.ps1`, chamado por `powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File`, sem shell no meio: no Claude Code com `command` + `args`; no Codex com a mesma linha em texto, com barras normais, que funciona igual em bash, cmd e PowerShell. O script lê o stdin como bytes e os envia como corpo para `127.0.0.1`, com o token de `SKYLE_TOKEN`, sempre com exit 0 e sem saída. O instalador remove as entradas antigas com `cmd.exe`, o caminho aceito não pode ter caracteres que um shell expanda, e o `skyle-presenca.cmd` foi apagado. Quem instalou os hooks deve rodar `.\scripts\instalar-hooks-presenca.ps1` de novo (#80)

## [0.11.0] - 2026-10-19

### Added

- CHANGELOG em português: a verificação e a linha do tempo leem `[Não lançado]`, `[Não publicado]` e `[Não lançada]` como `[Unreleased]` e as categorias Adicionado, Alterado/Modificado, Obsoleto/Descontinuado, Removido, Corrigido e Segurança como Added, Changed, Deprecated, Removed, Fixed e Security (sem diferenciar maiúsculas nem acentos); misturar português e inglês nos títulos do mesmo arquivo é aviso ("use um idioma só"), e um título aberto com nota depois (`[Não lançado] - previsto para 1.1.0`) é aviso de cabeçalho, não mais erro. A detecção do cadastro também reconhece o Keep a Changelog em português (#60)
- Paleta do modo escuro ("modo noite") na marca: `docs/marca/tokens.json` ganha a chave `tema`, com os tokens semânticos (fundo, superfícies, bordas, texto principal e secundário, links, estados, selos, cores dos agentes, foco, gráficos, céu e ilhas) em claro e escuro, e a chave `contraste`, com os pares de texto (4,5:1) e de componentes (3:1); `tokens.css` traz os mesmos valores, com o escuro em `:root[data-tema="escuro"]` e o turquesa da marca como destaque. Um teste automatizado calcula o contraste de todos os pares nos dois temas e confere o CSS contra o JSON (#61)
- Modo escuro ("modo noite") em todas as telas e estados: as cores fixas do CSS (início, kanban com arraste, bugs, changelog, commits, estatísticas, insights, sessão, atividade, paleta Ctrl+K, configurações, modais, avisos e demonstração) passam a usar os tokens semânticos do tema, e os avatares dos autores também. Seleções invertidas (abas, filtros, pílulas) trocam de lado no escuro. Os gráficos de tokens e de tempo usam `--sk-grafico-*` e `--sk-tempo-*`, com a paleta escura validada contra a superfície escura (luminosidade, croma, separação para daltonismo e contraste 3:1). Prints colados nos bugs nunca são invertidos nem escurecidos. No claro, para fechar o AA, os links e textos em turquesa usam o tom de link (`#0E7C70`), o botão verde e o vermelho e a contagem de bugs ficam um tom mais escuros, os textos de aviso, sucesso e erro usam os tons de texto dos estados e o foco usa o turquesa escuro (#62)
- Escolha do tema em `Configurações › Aparência`: Sistema (padrão, pelo `prefers-color-scheme`, acompanhando a mudança do computador na hora), Claro ou Escuro, guardada só neste navegador (`skyle.tema`). Um script mínimo no `index.html` aplica o tema antes da primeira pintura, sem clarão ao abrir, e a troca é seca (sem as transições de cor de cada botão). A paleta Ctrl+K ganha "Alternar tema" (#63)
- Home de céu noturno no modo escuro: degradê azul profundo, estrelas discretas e fixas, nuvens low poly escuras e translúcidas, facetas e cristais em tons da noite; a ilha ganha a variante noturna pelos tokens, sem duplicar o SVG (filtro mais escuro, luz suave no topo e sombra na base) e o farol de bug brilha mais, com um halo maior. Com "reduzir movimento", nada pisca nem se mexe (#65)
- Manual da marca (`docs/mockup/Marca.dc.html`) com a seção 06 "Modo noite": céu e ilhas à noite, a paleta escura (superfícies, texto, destaques, estados, autores e gráficos), os pares de contraste nos dois temas e as regras de escolha, de abertura sem clarão e dos gráficos (#66)

### Changed

- Roteiro da v1 no ESCOPO: a fase 16 (0.11.0) passa a incluir o CHANGELOG em português, além do modo escuro (#60)
- ESCOPO e README com a fase 16 implementada e a v1 completa (falta só o uso real para a 1.0.0), a seção Aparência nas Configurações e o relatório `docs/RELATORIO-FASE16.md`, com as capturas da demo nos dois temas (`docs/relatorio-fase16/`), a tabela de contraste e os selos dos CHANGELOGs do Catálogo de Livros (#64)

### Fixed

- O botão "Buscar Ctrl K" do topo aparecia sem estilo até a primeira abertura da paleta, porque o estilo dele vinha junto com a paleta carregada sob demanda; agora fica no CSS principal (#62)
- Painel "Versões" da aba Changelog: as três caixas lado a lado quebravam "CHANGELOG" e "pyproject.toml" no meio da palavra e desalinhavam as versões; agora cada fonte é uma linha, com o rótulo à esquerda e a versão alinhada à direita (#67)
- Início: a lista "Seus projetos" ia para o fim da página, depois dos painéis laterais (Insights, Atividade e Aguardando você); agora fica logo abaixo do mapa das ilhas, na mesma coluna (#68)

## [0.10.0] - 2026-10-15

### Added

- Tempo das tarefas: a coleta lê dos transcritos do Claude Code e das sessões do Codex só os horários e os tipos dos eventos (pedido, resposta, chamada e resultado de ferramenta, decisão de permissão, pergunta e fim do turno) e grava a linha do tempo de cada sessão em trechos de quatro partes: modelo pensando, ferramentas rodando (com o nome da ferramenta e, para comandos de terminal, só o nome do executável), esperando você (aprovação, pergunta ou próximo pedido) e pausa (acima de 30 min, fora do tempo ativo), com o modelo e o esforço de raciocínio do turno. Os trechos se ligam a projeto e card como os tokens; migração `0016` com cópia automática do banco antes, que relê o histórico das fontes sem duplicar os tokens (#47)
- Telas do tempo das tarefas: o detalhe do card mostra, ao lado dos tokens, o tempo de relógio (iniciado → em testes), o tempo ativo e a barra das quatro partes com os números, por agente e com as ferramentas que mais tomaram tempo; a aba Estatísticas ganha o tempo do período, a mediana de tempo ativo por card e por agente, os tokens de cada tipo por minuto ativo, o tempo por modelo e esforço e as ferramentas (e executáveis) que mais consomem tempo; o benchmark Claude × Codex inclui o tempo ativo mediano por card e a divisão modelo/ferramentas/espera; a página de sessão mostra as quatro partes e a faixa da linha do tempo, com as pausas estreitas. Rotas `GET /api/cards/{id}/uso`, `GET /api/projetos/{slug}/estatisticas` e `GET /api/sessoes/{hash}` trazem o tempo (#48)
- Insights do tempo das tarefas, com as mesmas regras de severidade, limiar ajustável e "entendi" da fase 14: card lento (tempo ativo acima de 3× a mediana dos cards terminados do projeto, com pelo menos 5), raciocínio dominante (mais de 60% do tempo ativo do card com o modelo pensando, apontando modelo e esforço), espera por aprovação (mais de 15% do tempo ativo esperando você, com a sugestão de revisar as aprovações automáticas das ferramentas de leitura), ferramenta lenta (um executável com mais de 25% do tempo ativo de um card) e agente mais lento (no mesmo tipo de card, um agente 2× mais lento que o outro, com pelo menos 3 cards de cada lado). As regras de proporção só avaliam cards com 10 min ativos ou mais; ESCOPO e README documentam o tempo das tarefas (#49)
- Projetos multirepo: um projeto passa a ter um ou mais componentes (ex.: backend e frontend), cada um com nome, tipo, pasta (host e container) ou repositório remoto, manifesto de versão, CHANGELOG e varredura de git próprios. A migração `0017`, com cópia automática do banco antes, transforma cada projeto existente num projeto com um componente só, espelho da pasta dele, sem mudança visível. O arquivo `VERSION` (texto puro X.Y.Z) entra entre os manifestos detectados; cards ganham a etiqueta opcional do componente; marcos, a versão-alvo opcional por componente. A aba Commits junta os repositórios por data com o componente de cada commit e o filtro `?componente=`; `#N` de qualquer componente liga ao card do projeto. A verificação do CHANGELOG roda por componente (o card sem componente é verificado no CHANGELOG que traz a entrada dele) e o selo do projeto é o pior entre eles; o Changelog aceita `?componente=` e o resumo traz a versão e o selo de cada componente. Rotas `GET/POST /api/projetos/{slug}/componentes`, `PATCH/DELETE /api/componentes/{id}` (remover nunca apaga nada do disco) e `PUT /api/projetos/{slug}/componentes/ordem` (#51)
- Telas do projeto multirepo: a Visão geral mostra as versões dos componentes lado a lado ("backend 1.3.0 · frontend 1.2.0") com o selo do CHANGELOG de cada um; a aba Commits junta os repositórios numa lista só, por data, com o chip do componente em cada commit, a situação de cada repositório e o filtro por componente; a aba Changelog ganha o seletor de componente, com a verificação e a linha do tempo dele e o selo do projeto (o pior entre eles); as Configurações do projeto ganham a seção Componentes, para adicionar, editar, remover (sem apagar nada do disco) e ordenar; o kanban ganha o filtro e o chip do componente, o detalhe do card escolhe o componente, e os marcos aceitam a versão-alvo por componente. Com um componente só, nada muda na interface (#53)
- Cadastro e agentes no multirepo: "Adicionar projeto" numa pasta que não é repositório mas contém repositórios (até 2 níveis) pergunta "Detectei N repositórios: cadastrar como componentes deste projeto?", com a lista marcável e o nome de cada componente, e grava o `.skyle.toml` (com `componente`) e o bloco do Skyle no AGENTS.md em cada repositório componente, sem commit, com os comandos de commit de cada um; `skyle init` faz a mesma detecção na pasta de cima. A detecção só lista nomes de pastas e lê git, CHANGELOG, manifestos e `.skyle.toml`, e pula `media/`, `node_modules/` e semelhantes. O MCP ganha o parâmetro opcional `componente` no `skyle_start` e no `skyle_done` (definições de 2.232 para 2.362 caracteres, +130); sem ele, o `skyle_done` procura a linha do CHANGELOG nos componentes e marca o único que a traz. Presença, coleta de tokens e tempo ligam ao projeto o `cwd` dentro de qualquer componente ou da pasta de cima, e os trechos de tempo guardam o componente (pela pasta ou pelo card), com o tempo por componente no card e na aba Estatísticas (#54)
- Editar e excluir cards criados por você: o detalhe do card ganha "Editar card" (título, tipo, descrição e passos, um por linha, até 7 com até 120 caracteres; os passos que continuam iguais mantêm o concluído) e "Excluir card", com confirmação; cards criados por agentes não mostram essas ações. Rota `DELETE /api/cards/{id}` (só para cards seus; o número não é reaproveitado e os anexos são apagados) e `passos` no `PATCH /api/cards/{id}` (#41)
- Descrição e passos ao criar um card: o formulário "+ Adicionar card" do kanban ganha a descrição e os passos (um por linha, até 7 com até 120 caracteres, com o aviso do limite), que viram a checklist do card; `POST /api/projetos/{slug}/cards` aceita `passos` (#42)

### Changed

- Roteiro da v1 no ESCOPO: a fase 15 (0.10.0) passa a incluir o tempo das tarefas, com as quatro partes do tempo de cada card (modelo pensando, ferramentas, espera pelo usuário e pausas), além do multirepo (#46)
- Relatório parcial da fase 15 em `docs/RELATORIO-FASE15.md`, com o diagnóstico do tempo das tarefas sobre uma cópia do banco real (mediana de tempo ativo por card e divisão em quatro partes do Claude e do Codex, os 5 cards mais lentos e os insights disparados); sessões de subagente do Codex, inclusive o revisor automático de aprovações, não somam tempo (#50)
- Relatório da fase 15 com a verificação real do Catálogo de Livros como multirepo num banco temporário (versões, selos e commits de cada componente, sem gravar nada nas pastas de projetos externos) e o passo a passo do cadastro pela interface (#55)
- Pacote do frontend menor: as telas pesadas (Estatísticas, Atividade, Configurações, página de sessão e a paleta Ctrl+K) são carregadas sob demanda, por rota. O JavaScript baixado na abertura caiu de 551,3 kB (161,0 kB gzip) num arquivo só para 466,7 kB (140,3 kB gzip: 429,1 kB do app e 37,6 kB do runtime do React), e o aviso de pacote acima de 500 kB sumiu do build (#56)
- Relatório da fase 15 completo em `docs/RELATORIO-FASE15.md` (pacote do frontend, causa do teste instável, gates, migrações e container), ESCOPO e README com a fase 15 implementada e o fechamento da 0.10.0 pendente; o nome do executável ignora o `timeout` na frente do comando, e o insight de ferramenta lenta sugere outra ação quando o tempo foi de espera por subagentes ou pausas (#58)
- Painel Insights da aba Estatísticas recolhido por padrão: o cabeçalho mostra só o resumo ("3 insights nos últimos 7 dias: 1 alerta, 2 atenção") e o "Copiar resumo para análise"; a lista abre ao clicar em "Insights" (#43)
- Painel Verificações da aba Changelog recolhido por padrão: o cabeçalho mantém o selo, o resumo ("2 ok, 3 avisos, 1 indisponível") e o "Copiar pedido para o agente"; a lista abre ao clicar em "Verificações" (#52)
- Manifestos do backend e frontend sincronizados em `0.10.0` para fechamento da versão; ESCOPO, README e relatório da fase 15 marcam a versão como preparada (#59)


### Removed

- Chip de tokens da semana nas ilhas do Início: o mapa fica só com nome, legenda e etiquetas; os tokens do workspace continuam no topo da tela (#44)

### Fixed

- Teste instável do chip de atualização: "Atualizado agora" aparece na primeira resposta, com outras leituras da tela ainda no caminho, e uma delas chegando depois da falha simulada apagava o "sem conexão"; o teste agora espera as leituras já disparadas antes de simular a falha. Com o carregamento sob demanda, três testes passaram a pagar a transformação das telas pelo Vite dentro do próprio tempo limite: o setup dos testes importa essas telas antes, o teste da paleta reimporta a paleta depois do mock do cliente, e o foco do campo da paleta (dado no quadro de animação seguinte) é esperado. O teste do lote incremental da Atividade caiu de 1,9 s para 0,5 s buscando o evento por texto em vez de por papel entre 50 eventos (#57)

## [0.9.0] - 2026-10-14

### Added

- Dados por chamada e por sessão para os insights: cada `PreToolUse` dos hooks grava o nome da ferramenta e só o nome-base do arquivo, ligado à sessão pelo mesmo hash da coleta de tokens (retenção de 90 dias); resumo por sessão recalculado a cada coleta, com chamadas, início, fim, tempo ativo (sem as pausas de mais de 30 min entre chamadas), contexto médio e máximo (entrada nova + cache lido + cache criado), saída total, compactações detectadas (o contexto cai para no máximo metade depois de passar de 60 mil), maior trecho sem compactação, maior sequência de saída quase nula e os cards ligados. Rota `GET /api/sessoes/{hash}` com a linha do tempo das chamadas, só números e nomes; migração `0015`, com cópia automática do banco antes (#37)
- Motor de insights de uso no servidor, sem chamar IA e sem gastar tokens, recalculado junto com cada coleta sobre os últimos 7 dias: contexto alto (média por chamada acima de 200 mil num projeto e agente), possível loop (20 chamadas seguidas com saída de até 30 tokens, ou a mesma ferramenta no mesmo arquivo 12 vezes em 10 min), card caro (acima de 3× a mediana dos cards concluídos do projeto, com pelo menos 5), queda de cache (15 pontos abaixo da média das 4 semanas anteriores, apontando modelo novo quando houver), faixa longa da OpenAI (% das chamadas do Codex acima de 272 mil e o custo extra equivalente), uso sem card (acima de 30% dos tokens), pasta fora dos projetos (só o nome da última pasta) e sessão muito longa (mais de 4 h de tempo ativo ou 300 chamadas seguidas sem compactação). Cada insight tem severidade, título, o número que disparou, explicação, ação sugerida e link para os dados; "entendi" esconde até a condição piorar e "ignorar este tipo" vale por projeto. Limiares documentados e ajustáveis; rotas `GET /api/insights`, `POST /api/insights/{id}/entendi`, `POST /api/insights/{id}/ignorar`, `GET`/`DELETE /api/insights/ignorados`, `GET`/`PUT /api/insights/limiares` e `GET /api/insights/resumo` (resumo só com números agregados para colar numa conversa) (#38)
- Telas dos insights de uso: painel "Insights" no topo da aba Estatísticas, do mais grave ao mais leve, com explicação, ação sugerida, link para os dados, "Entendi", "Ignorar este tipo" e o botão "Copiar resumo para análise" (só números agregados do período escolhido); cartão "Insights da semana" na home com os 3 mais importantes do workspace; selo no detalhe do card e do bug que disparou um insight; página de sessão (`/sessoes/<hash>`), aberta pelo link do insight, com indicadores, linha do tempo do contexto e da saída por chamada, compactações marcadas, cards ligados, tabela das chamadas e os passos de ferramenta dos hooks, só com números e nomes; e a seção Configurações › Insights, com os limiares (padrão de cada um, "Salvar e recalcular" e "Voltar aos padrões") e os tipos ignorados, que podem voltar a aparecer (#39)

### Changed

- Manifestos do backend e frontend sincronizados em `0.9.0` para fechamento da versão (#45)
- Relatório da fase 14 em `docs/RELATORIO-FASE14.md`, com o diagnóstico dos insights sobre os dados reais (insights disparados, contexto médio do Claude e do Codex por projeto, as 5 sessões de maior contexto médio e a busca por loops) e os gates de verificação (#40)
- Marco novo entra no topo da lista do projeto, e os demais descem uma posição; uma ordem informada na criação continua valendo (#35)
- Roteiro da v1 no ESCOPO: fase 14 passa a ser insights de uso (0.9.0), multirepo vai para a fase 15 (0.10.0) e modo escuro para a fase 16 (0.11.0), antes da 1.0.0; nova seção "Insights de uso" com as regras, os limiares e as telas (#36)

## [0.8.0] - 2026-10-14

### Added

- Busca global indexada por projetos, cards e bugs com tolerância a erros de digitação (#32)
- Paleta global Ctrl+K/Cmd+K com abas pesquisáveis, ações rápidas acessíveis e resultados realçados com segurança (#33)
- API de atividade com histórico global filtrável e cursores estáveis, polling incremental em ordem de ID e eventos de tags, versões publicadas e transições do selo (#29)
- Página Atividade com histórico por workspace, filtros de período/projeto/ator/tipo, links para cards e abas, paginação por cursor, rolagem contínua e atualizações integradas ao polling existente. A home abre o histórico já filtrado quando há um único projeto no workspace; links de card e bug restauram o detalhe pela URL. (#30)

### Changed

- README e roteiro v1 atualizados; documentação da fase 13 consolidada com critérios e evidências finais de backend, busca, interface, QA autenticada e container saudável. (#31)
- Manifestos do backend e frontend sincronizados em `0.8.0` para fechamento da versão (#34)

## [0.7.0] - 2026-10-13

### Added

- Tabela de preços com o preço oficial de API de cada modelo em uso, pesquisado por um agente só nas páginas oficiais da Anthropic e da OpenAI: entrada, saída, cache lido, gravação de cache de 5 min (a usada no custo) e de 1 h, "raciocínio cobrado como saída", faixas por tamanho da entrada (a OpenAI cobra mais acima de 272 mil tokens; cada requisição usa a sua faixa) e "sem preço público" para modelo sem preço de API, que fica fora do custo sem estimativa. Cada preço mostra a fonte (link exato) e a data da consulta; o botão "Atualizar preços" mostra a última consulta e as páginas usadas, e o servidor continua sem acessar a internet. Totais por agente ganham `tokens_sem_preco`; rota `GET /api/uso/precos/consulta`; migração `0011` (#23)
- Aba Estatísticas do projeto: filtro de 7, 14 ou 30 dias ou personalizado (data inicial e final), com variação contra o período anterior de mesmo tamanho e aviso quando não há histórico para comparar; indicadores de entrada nova, saída (com o raciocínio dentro), cache lido, cache criado, taxa de acerto de cache e custo equivalente em API, sempre com o aviso de que em assinatura não é o valor pago e com os tokens de modelos sem preço contados fora do custo; tokens por dia (até 14 dias) ou por semana em barras empilhadas por tipo, com o cache lido em tom mais claro (e a opção de tirá-lo da escala para ver os outros tipos), legenda, rótulo acessível em cada barra e a série também em tabela; cards mais caros, que abrem o detalhe no Kanban; mix de modelos; consumo do ai-memory separado (chamadas de consolidação, tokens indisponíveis na 2.6.0); uso "sem card"; e benchmark Claude × Codex por card concluído no período (medianas de entrada nova, saída, cache lido, custo e tempo até Em testes, saída e entrada nova por bug corrigido e taxa de reabertura), com o n de cada lado e aviso abaixo de 5 cards por agente. As barras crescem da base em cascata e as horizontais da esquerda (700 ms), sem animação com "reduzir movimento". Rota `GET /api/projetos/{slug}/estatisticas` (#25)
- Home com os tokens dos últimos 7 dias: um chip discreto em cada ilha (entrada nova, saída e cache lido, com todos os tipos no rótulo acessível) e a linha do workspace no topo, por tipo e com o custo equivalente; o detalhe do card e do bug mostra os tokens do card por tipo e por agente, com o custo equivalente e os tokens sem preço fora dele. Rotas `GET /api/workspaces/{id}/uso-semana` e `GET /api/cards/{id}/uso` (#26)
- Visão geral do uso em Configurações > Fontes de uso: tokens por tipo e custo equivalente de cada projeto no período (7, 14, 30 dias ou personalizado, padrão 30), com o workspace, as consolidações do ai-memory, a linha "fora dos projetos" destacada com o aviso para cadastrar essas pastas e a soma de cada tipo. Rota `GET /api/uso/projetos`; em `GET /api/uso/totais`, cada projeto passa a trazer `tokens` e `sem_card` por tipo no lugar do `total` (#27)

### Changed

- Tokens sempre separados por tipo: a tabela de uso das Configurações troca a coluna "Total" por entrada nova, saída, raciocínio (já incluído na saída), cache lido e cache criado, e o campo `total` sai dos totais por agente da API. A auditoria da contagem (3 sessões de cada agente recalculadas do zero) confirmou que o coletor conta cada mensagem do Claude Code uma vez e soma só o passo do Codex; os bilhões vêm do cache lido, cerca de 98% do Claude e 97% do Codex (#22)

### Fixed

- Codex: uma sessão derivada (`forked_from_id`) grava o próprio `session_meta` e, em seguida, o da sessão de origem, e o coletor ficava com o id da origem. Os eventos da derivada iam para a sessão de origem e, quando o ordinal coincidia, se fundiam com os dela: na base real, 12 arquivos e 333 eventos, com cerca de 33 milhões de tokens de cache lido, 0,3 milhão de entrada e 52 mil de saída a menos (0,7%). Agora vale o primeiro `session_meta` do arquivo; a migração `0012` guarda uma cópia do banco em `backups/`, apaga o uso coletado e as posições de leitura (os preços ficam) e a próxima coleta reimporta tudo (#28)
- O card em andamento de um agente sem hooks de presença configurados (opcionais) aparecia sempre "parado · sem sinal recente" no Kanban, mesmo com o agente trabalhando nele. Agora, sem sinal de hook, o card usa a última chamada MCP do agente naquele card (`skyle_start` ou `skyle_passo`): "trabalhando · via MCP" até 15 minutos depois dela e "parado" com a hora da chamada depois disso (#24)

## [0.6.0] - 2026-10-13

### Added

- Chip "Atualizado há X" no cabeçalho da home, do projeto e das Configurações, com o tempo desde a última leitura bem-sucedida da API (eventos, presença, status dos agentes e resumos) ou "sem conexão · tentando de novo" quando a última leitura falhou; o botão ao lado relê tudo o que está na tela e, na tela de projeto, pede antes uma varredura de git e CHANGELOG pela rota `POST /api/projetos/{slug}/varredura`, limitada a uma vez a cada 10 s por projeto (429 com `Retry-After`). O ícone gira enquanto atualiza, exceto com "reduzir movimento" (#19)
- Coleta de tokens sem custo para os agentes, lendo os registros que eles já gravam, montados no container somente leitura e opcionais (`SKYLE_FONTE_CLAUDE`, `SKYLE_FONTE_CODEX` e `SKYLE_FONTE_AI_MEMORY` no `.env`; sem a variável, a fonte fica desligada): transcritos JSONL do Claude Code, sessões do Codex (`token_count`) e o log do ai-memory, cuja versão 2.6.0 só registra as consolidações por LLM, então o Skyle conta as chamadas e marca os tokens como indisponíveis. Guarda só números e metadados (agente, modelo, horário, tokens de entrada, saída, cache lido, cache criado e raciocínio, e o `cwd`); ids de sessão, de mensagem e nomes de arquivo ficam como hash, e nenhum texto das conversas é guardado, registrado em log ou devolvido. Leitura incremental por arquivo, importação do histórico na primeira execução e sem duplicar mensagens; o uso é ligado ao projeto pelo `cwd` (ou fica "fora dos projetos") e ao card pelo intervalo `skyle_start` → `skyle_done` ou de presença (ou fica "sem card"); migração `0010` (#21)
- Seção "Fontes de uso" nas Configurações do Skyle: estado de cada fonte (ligada ou desligada, último arquivo lido, sessões importadas, erros), botão "Reimportar", total de tokens dos últimos 7 dias por agente e tabela de preços por modelo, que começa vazia; o custo só aparece para modelos com preço e sempre como "custo equivalente em API". Rotas `GET /api/uso/fontes`, `POST /api/uso/fontes/{fonte}/reimportar`, `GET /api/uso/totais` e `GET/PUT/DELETE /api/uso/precos` (#21)

### Changed

- A coluna "Concluído" do kanban mostra os cards do mais recente ao mais antigo e só os últimos 5, depois dos filtros, com o botão "Mostrar tudo (N)" / "Mostrar menos"; o número fica nas Configurações do projeto ("Cards visíveis em Concluído", campo `visiveis_concluido`, de 1 a 200); migração `0009` (#20)

### Fixed

- Na home, a ilha que fica na primeira fileira não sai mais pelo topo do mapa ao flutuar: o mapa reserva folga para a flutuação, o hover e a sombra do rótulo, as ilhas não passam das bordas laterais, nomes longos são cortados com reticências e, quando o mapa fica estreito demais para duas ilhas lado a lado (como no celular), elas ficam numa coluna só, sem rolagem lateral (#18)

## [0.5.0] - 2026-10-13

### Added

- Verificação do CHANGELOG no servidor, sem tokens de agente, a cada 60 s junto com a varredura do git e ao abrir a aba Changelog, com cache refeito quando mudam o CHANGELOG.md, os manifestos, o HEAD, as tags ou os cards: formato Keep a Changelog, versão (CHANGELOG × manifesto × última tag SemVer), tags sem seção e seções sem tag, atraso (commits em código depois do último commit no CHANGELOG, sem contar merge, `chore(release)`, docs, testes e `.md`), cards em testes ou concluídos sem entrada e linhas do `skyle_done` pendentes de commit, que viram `changelog_confirmado` quando chegam ao HEAD; selo verde, amarelo, vermelho ou cinza por projeto; rota `GET /api/projetos/{slug}/verificacao` e `selo_changelog` na listagem de projetos. O Skyle só lê o CHANGELOG, nunca o altera (#15)
- Projetos só com repositório verificam formato, versão × tag, tags e cards pela API do GitHub ou do GitLab, com cache de 5 minutos; atraso e pendente de commit ficam "indisponível sem pasta local" (#15)
- Campo "manifesto de versão" no projeto (`manifesto_versao`, com a detecção automática como sugestão) e opção "não precisa de entrada" no card (`changelog_dispensado`), que tira o card da verificação; migração `0008` (#15)
- Painel "Verificações" acima da linha do tempo na aba Changelog, com as seis verificações, o estado de cada uma, os itens envolvidos (cards levam ao Kanban ou a Bugs, commits à aba Commits), as versões de CHANGELOG, manifesto e tag lado a lado e o botão "Copiar pedido para o agente", que copia "Corrija o CHANGELOG deste projeto: <itens>. Siga a skill stawix-pipeline." (#16)
- Selo do CHANGELOG na Visão geral (com a primeira pendência e o atalho para as verificações) e no cartão do projeto na home (#16)
- Detalhe do card mostra a linha do CHANGELOG como "pendente de commit" ou "confirmado" e tem a opção "não precisa de entrada"; Configurações do projeto ganham o campo "manifesto de versão", com os manifestos encontrados e a sugestão automática (#16)

### Changed

- Nos testes do frontend, as tentativas que falham durante um `findBy`/`waitFor` deixam de montar a página inteira em texto (o DOM continua no erro final), e o teste longo de Bugs busca só nas pílulas de situação e no detalhe; o teste de concluir e reabrir volta ao tempo limite padrão (#17)
- O Vitest roda com metade dos núcleos (`maxWorkers: '50%'`): com um worker por núcleo lógico, os testes de tela disputavam a CPU e qualquer pico da máquina passava dos 5 s; o total segue em cerca de 30 s e o teste mais lento caiu de 3,6 s para 1,4 s (#17)

### Fixed

- Entradas do CHANGELOG que citam vários cards separados por espaço, como `(#12 #13 #14)`, passam a ligar todos os cards na linha do tempo (#15)
- Teste instável de Bugs: cada mudança no DOM disparava uma busca por papel na tela inteira e, a cada falha, a página inteira era montada em texto; isso tomava cerca de 74% da CPU do teste e, com a máquina ocupada, estourava os 5 s. Com as buscas limitadas e o erro barato durante o polling, o fluxo caiu de 1,9 s para 0,8 s (#17)
- Teste instável das bolinhas de conexão: o horário de referência e os sinais vinham de dois `Date.now()` seguidos, e a virada de um milissegundo entre eles mostrava "há 2 min" em vez de "há 3 min"; agora tudo sai de um único instante (#17)

## [0.4.0] - 2026-10-10

### Added

- Página "Configurações" do Skyle (`/configuracoes`), com entrada fixa na barra lateral e seções Token de acesso, Agentes (status, hooks e o comando do `instalar-hooks-presenca.ps1`), Workspaces (criar, renomear, trocar a cor e reordenar), Integrações git e Sobre (versão, pasta raiz no host e no container, banco e link para o README); o bloco "Agentes via MCP" da barra lateral abre a seção Agentes; rotas `GET /api/sobre` e `GET /README.md` (#12)
- Aba Commits dos projetos com pasta, lida do git local sem rede nem credenciais: branch atual, commits recentes paginados (hash curto, mensagem, autor, data relativa), tags nos commits, última tag, versão do manifesto e "à frente/atrás" quando há referência local do remoto; rota `GET /api/projetos/{slug}/commits` (#13)
- `#N` na mensagem do commit (um ou vários, como `(#10 #11)`) liga o commit ao card do projeto, com um evento "sistema" por ligação nova, sem duplicar pelo hash; commits de merge não ligam. O detalhe do card e do bug lista os commits ligados (`GET /api/cards/{id}/commits`) (#13)
- Rede de segurança: commit novo que cita um card em "A fazer" ou "Em andamento" o move para "Em testes" (ator sistema), nunca para "Concluído"; a primeira leitura de um repositório só liga, sem mover (#13)
- Varredura incremental do git em segundo plano a cada 60 s (`SKYLE_INTERVALO_GIT`), só nos projetos com pasta, a partir do último hash visto, e também ao abrir a aba Commits; erro numa pasta não afeta as outras (#13)
- GitHub e GitLab por token pessoal na seção "Integrações git" das configurações, com GitLab próprio pelo endereço da instância, recomendação de token só de leitura e botões "Testar conexão" e "Remover"; o token nunca volta inteiro pela API (só os 4 últimos caracteres) nem vai para log ou evento; rotas `GET /api/integracoes`, `PUT` e `DELETE /api/integracoes/{github|gitlab}` e `POST /api/integracoes/{github|gitlab}/testar` (#14)
- Projetos só com repositório leem a aba Commits pela API do GitHub ou do GitLab, com cache de 5 minutos, link de cada commit no site e a mesma ligação `#N` com os cards (#14)

### Changed

- A aba Configurações do projeto fica só com os campos do projeto; o token de acesso e "Conectar Claude Code e Codex" passaram para a página de configurações do Skyle (#12)
- `docs/ESCOPO.md` e README descrevem a página de configurações do Skyle, a aba Commits, a ligação `#N` com cards e as integrações com GitHub e GitLab (#12 #13 #14)

### Security

- O git deixa de usar `safe.directory=*`: libera só a pasta raiz montada (`/projetos/*`) e a pasta do projeto lida, quando está dentro dela, para contornar o "dubious ownership" do container (#13)

## [0.3.0] - 2026-10-10

### Added

- Bolinhas de conexão de Claude Code e Codex na barra lateral e em "Conectar Claude Code e Codex": verde com sinal nos últimos 10 min, cinza com sinal antigo e contorno vazio quando nunca conectou, com "MCP há 3 min · hooks há 1 min" indicando qual canal falta; rota `GET /api/agentes/status` com o último sinal de MCP (chamada de ferramenta, agente pelo `clientInfo`) e de hooks, gravado no máximo uma vez por minuto por agente e sem evento no histórico (#10)
- "Gerar novo token" nas Configurações (seção global "Token de acesso"), com confirmação: o token aparece uma única vez, com botão copiar e o comando `SetEnvironmentVariable` para atualizar `SKYLE_TOKEN`; o token antigo deixa de valer na hora para API, MCP e hooks, este navegador passa a usar o novo sem sair e o evento "token trocado" é registrado sem o valor; rota `POST /api/token/rotacionar` (#11)

### Changed

- Roteiro revisado no `docs/ESCOPO.md`: git, verificação de CHANGELOG, estatísticas, feed e Ctrl+K entram na v1 (fases 8 a 13, até a 1.0.0); a v2 passa a ter backup, vários dispositivos, os itens do antigo v3 e a publicação open source; o webhook do GitHub sai do escopo e a leitura do `git log` da pasta liga `#24` ao card (#9)

## [0.2.0] - 2026-10-09

### Added

- Script `scripts/instalar-hooks-presenca.ps1`: instala ou remove (`-Remover`) os hooks de presença nos arquivos globais do Claude Code e do Codex, mesclando com o que já existe, com cópia de segurança e sem duplicar (#7)
- Modo demonstração com dados fictícios em memória e primeiro acesso guiado para workspace e clientes MCP (#4)
- Interface base: barra lateral com os projetos, abas de workspace e tela de token de acesso, guardado só no navegador (#1)
- Início com o arquipélago: uma ilha por projeto, com estágio, atividade, farol de bug e "aguardando você" vindos da API, nuvens e cristais low poly, legenda, próximo passo e cartões dos projetos (#1)
- Componente `Island` em SVG, portado do mockup, com estágio, calor, farol e tipo de projeto (#1)
- Tela de projeto com abas (Visão geral, Kanban, Bugs, Changelog, Commits, Configurações); a Visão geral mostra "Onde parei", o marco atual e a contagem por coluna, e as demais abas ficam provisórias (#1)
- Animações de abrir e voltar do projeto, de troca de abas e das ilhas, nuvens e cristais, todas desligadas com "reduzir movimento" (#1)
- Kanban em tela cheia com arrastar e soltar (também pelo teclado), ordem salva na API, filtros por marco, tipo, autor e concluídos antigos, e criação de cards em "A fazer" (#2)
- Limite de cards em "Em andamento" por projeto (padrão 3), com aviso quando passa do limite (#2)
- Cards mostram selo do autor, nota deixada pelo agente no `skyle_done` e linha do CHANGELOG (#2)
- Aba Bugs com lista por situação, detalhe com passos, esperado, obtido, causa, prints e histórico, botões "Testei, concluir" e "Reabrir", edição e "Reportar bug" (#2)
- Print colado com Ctrl+V (ou escolhido do computador) vira anexo do bug (#2)
- "Onde parei" editável na Visão geral e painel de marcos para criar, editar, ordenar, concluir e reabrir (#2)
- Aba Configurações para editar os campos do projeto; o slug aparece só para leitura (#2)
- Painéis "Atividade" e "Aguardando você" na home, com os eventos e os cards em testes do workspace (#2)
- Rotas `GET /api/workspaces/{id}/eventos` e `GET /api/workspaces/{id}/aguardando`, e filtro `card_id` nos eventos do projeto (#2)
- Atualização incremental em tempo real das telas afetadas, com pausa em abas ocultas, recuperação com backoff e aviso curto de movimentos dos agentes (#6)
- Presença de Claude Code e Codex por hooks globais, com atividade efêmera na ilha e no card correspondente (#7)
- Checklist curta de até sete passos por card, atualizada pelo agente e exibida com progresso no Kanban e nos detalhes (#8)
- Modal "Adicionar projeto" nos quatro modos (pasta existente, nova pasta, só repositório e ideia), com o que foi detectado e a escolha dos arquivos a criar antes de gravar, sem commit (#3)
- Pasta raiz dos projetos montada no container (`SKYLE_RAIZ_PROJETOS` e `SKYLE_RAIZ_HOST`), com conversão entre o caminho do host e o do container; navegação e escrita ficam restritas a ela e recusam "..", caminhos absolutos e links simbólicos ou junctions para fora (#3)
- Detecção da pasta: remoto do git (sem usuário nem token), stack e tipo da ilha, versão do manifesto, última tag, CHANGELOG, `AGENTS.md`, `CLAUDE.md`, `.ai-memory.toml` e `.skyle.toml` (#3)
- Gravação de `.skyle.toml`, `CHANGELOG.md`, do bloco do Skyle no `AGENTS.md` (o `templates/AGENTS-bloco.md` da skill stawix-pipeline) e do import no `CLAUDE.md`, só entre os marcadores `<!-- skyle:start -->`/`<!-- skyle:end -->`: não sobrescreve o arquivo, não toca nos blocos do ai-memory e não duplica ao rodar de novo (#3)
- Nova pasta criada com `git init`, sem commit (#3)
- Orientação de integração com a memória opcional quando a pasta não tem marcador (revista na fase 19 para apontar ao projeto original) (#3)
- Botão "Promover" para ligar uma ideia a uma pasta ou repositório (#3)
- Aba Changelog com o `CHANGELOG.md` da pasta como linha do tempo, entradas ligadas aos cards pelo `(#N)` e selo da tag do git (#3)
- CLI `skyle init` (`pip install -e backend`): mesma detecção, pergunta workspace e slug, cadastra pela API com `SKYLE_TOKEN` e grava os mesmos arquivos (#3)
- Rotas `GET /api/pastas`, `POST /api/pastas/detectar`, `POST /api/pastas/gravar` e `GET /api/projetos/{slug}/changelog` (#3)

### Changed

- README com instalação Docker, configuração de token e conexão MCP; acabamento com override completo de reduzir movimento (#4)
- Fontes Bricolage Grotesque, DM Sans e JetBrains Mono embutidas no app em vez de carregadas do Google Fonts: o painel funciona sem internet (#1)
- Projeto com só um dos caminhos (host ou container) ganha o outro ao ser salvo e na inicialização do servidor; os projetos já cadastrados com `pasta_host` recebem `pasta_container` (#3)
- Imagem Docker com git, e o `docker-compose.yml` monta em `/projetos`, com escrita, a pasta definida em `SKYLE_PASTA_PROJETOS` no `.env` (#3)
- Projetos em modo ideia mostram só as abas Visão geral e Configurações (#3)
- Typer entra como dependência do backend, para a CLI (#3)

### Fixed

- Cards novos e cards antigos sem marco passam a acompanhar o marco aberto; o detalhe permite escolher um marco ou deixar o card sem vínculo (#5)
- Um PATCH de card sem mudança real (mesma coluna e posição) não registra mais um evento de reordenação (#2)
- Migrações do banco rodam com as chaves estrangeiras desligadas, para que tabelas recriadas pelo SQLite não apaguem cards e eventos em cascata (#2)

## [0.1.0] - 2026-10-09

### Added


<!-- ai-memory-local:changelog:start -->
- Integração local de memória por projeto com captura allowlist.
<!-- ai-memory-local:changelog:end -->

- Documentação de concepção: escopo fechado da v1 (`docs/ESCOPO.md`), guia de implementação (`docs/HANDOFF.md`), mockup e protótipo (`docs/mockup/`) e tokens de marca (`docs/marca/`).
- Regras para agentes em `AGENTS.md`, importadas pelo `CLAUDE.md`.
- Skill `stawix-pipeline` no projeto (`.claude/skills/` e `.codex/skills/`) e uso do ai-memory para a memória das sessões.
- Escopo v2: estatísticas incluem o consumo de LLM do ai-memory; o Skyle passa a ser o único lugar de métricas de uso.
- Servidor FastAPI com a rota `/health`, servindo a interface compilada (rotas da interface caem no `index.html`).
- Banco SQLite em `/data/skyle.db` com SQLModel e migrações Alembic aplicadas na inicialização; primeira migração cria a tabela `config`.
- Token de acesso gerado na primeira execução, salvo no banco e mostrado uma única vez no log.
- Interface inicial em React + TypeScript + Vite com o símbolo e os tokens de marca, mostrando o estado do servidor.
- Imagem Docker multi-stage e `docker-compose.yml` de exemplo, publicando só em `127.0.0.1:8420`, com volume de dados.
- README com instruções de desenvolvimento e de execução via Docker.
- Modelos de dados da v1 (workspace, projeto, marco, card, bug, anexo e evento) com a migração `0002`.
- Cards numerados em sequência por projeto (`#1`, `#2`...), sem reaproveitar números.
- API REST em `/api` para workspaces, projetos, resumo da ilha, cards, bugs, anexos de imagem, marcos e eventos, protegida pelo token (`Authorization: Bearer`).
- Estado da ilha calculado na hora: atividade (7 e 30 dias), estágio pelo progresso do marco atual (25% e 70%), farol de bug e "aguardando você".
- Toda escrita pela API registra um evento com ator "você" e atualiza a última atividade do projeto.
- Regra "só você conclui": agentes não conseguem mover cards para "Concluído".
- Conclusão e reabertura de marcos (`PATCH /api/marcos/{id}`) e download de anexos (`GET /api/anexos/{id}`).
- Servidor MCP em `/mcp` (SDK oficial `mcp` 2.3, transporte HTTP streamable), protegido pelo mesmo token da API, com as ferramentas `skyle_start`, `skyle_done`, `next_bug` e `add_card`, de descrição curta e resposta em uma linha.
- Agente (Claude ou Codex) reconhecido pelo `clientInfo` do cliente MCP, com o parâmetro `agente` para outros clientes; os agentes nunca concluem cards.
- Seção "Conectar agentes" no README, com a configuração do Claude Code e do Codex lendo o token de variável de ambiente.
