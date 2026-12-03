# Backup local

Português (Brasil) · [English](en/backup.md)

O Skyle guarda tudo num banco SQLite e numa pasta de anexos. O backup local junta os dois num pacote `.zip`, conferido por sha256, numa pasta que você escolhe.

- [Onde ficam os pacotes](#onde-ficam-os-pacotes)
- [Quando o backup roda](#quando-o-backup-roda)
- [Segredos](#segredos)
- [Restaurar](#restaurar)
- [Pela linha de comando](#pela-linha-de-comando)
- [Formato do pacote](#formato-do-pacote)

## Onde ficam os pacotes

**Com Docker**, defina no `.env` uma pasta do seu computador, de preferência em outro disco ou numa pasta sincronizada (OneDrive, Google Drive, Dropbox, Syncthing):

```dotenv
SKYLE_PASTA_BACKUP=/caminho/para/os/backups
```

Ela é montada em `/backups` dentro do container. Rode `docker compose up -d` depois de mudar o `.env`. Sem a variável, os pacotes ficam em `/data/backups`, no mesmo volume dos dados, e **Configurações › Backup** avisa: se o volume se perder, o backup vai junto.

**Sem Docker**, use `SKYLE_BACKUP_DIR` com a pasta. Sem ela, os pacotes ficam em `backups/` dentro da pasta de dados.

A versão desktop da v2 vai usar a pasta do usuário do sistema; o código já separa o destino atrás de uma interface simples.

## Quando o backup roda

- **Todo dia**, no horário escolhido em **Configurações › Backup** (padrão 03:00, no fuso do navegador em que você salvou).
- **Na inicialização**, se o último backup que deu certo tiver mais de 24 h (por exemplo, o computador estava desligado no horário).
- **Quando você pede**: "Fazer agora" na tela ou `skyle backup` no terminal.

Para desligar o automático, defina `SKYLE_BACKUP_AUTOMATICO=0`.

**Retenção.** Ficam o pacote mais novo de cada um dos últimos 7 dias, 4 semanas e 6 meses que têm backup. Um pacote pode valer por mais de um período, então sobram no máximo 17. O mais novo sempre fica, então o único backup válido nunca é apagado. Pacotes ilegíveis não são apagados pela retenção.

**Cópias antigas de desenvolvimento.** Migrações podem deixar cópias SQLite (`fase*.sqlite` e `antes-*.sqlite`) na pasta `backups` dentro do diretório de dados do Skyle (padrão `data/backups`; configurável por `SKYLE_DATA_DIR`). A seção **Configurações › Backup** lista esses arquivos com tamanho e data, separados dos pacotes `.zip`. Para removê-los, confira a lista e confirme explicitamente; se ela mudar antes da remoção, o Skyle pede que você atualize e confirme de novo. Essa ação não remove pacotes `.zip`, arquivos fora dessa pasta nem segue links simbólicos. Abrir ou configurar o backup nunca remove arquivos.

**Aviso na home.** Um chip discreto aparece no início quando o último backup falhou, quando ele tem mais de 48 h ou quando ainda não há nenhum. Ele leva à seção Backup.

## Segredos

O banco guarda três segredos: o token do Skyle e os tokens do GitHub e do GitLab. Escolha o que fazer com eles em **Configurações › Backup**:

| Modo | O pacote leva | Ao restaurar |
| --- | --- | --- |
| **Excluir os segredos** (padrão) | Nada dos segredos | Os segredos desta máquina continuam valendo |
| **Criptografar com senha** | Tudo, com o pacote inteiro cifrado | Pede a senha; os segredos voltam a ser os do pacote |
| **Incluir sem criptografia** | Os segredos em texto aberto | Os segredos voltam a ser os do pacote |

No modo criptografado, o pacote é cifrado com AES-256-GCM e a chave é derivada da senha por scrypt, com a biblioteca `cryptography`. Para o backup diário funcionar sem você, a senha fica guardada nesta máquina, no banco do Skyle; ela nunca volta pela API e nunca entra no pacote. Guarde a senha também fora do Skyle: sem ela, o pacote não abre em outra máquina.

As configurações do backup (modo, horário, senha e a situação do último backup) são desta máquina: nunca entram no pacote e continuam as mesmas depois de uma restauração.

## Restaurar

Em **Configurações › Backup**, escolha um pacote da lista ou envie um `.zip` e confirme. O Skyle:

1. confere o manifesto, o sha256 de cada arquivo, a senha (no pacote criptografado) e o `integrity_check` do banco;
2. recusa um pacote de um Skyle mais novo (schema que esta versão não conhece) e migra um pacote de um Skyle mais antigo;
3. faz um backup do estado atual (motivo "antes de restaurar");
4. para as tarefas de fundo, troca os anexos e o banco de uma vez e retoma tudo;
5. registra o evento "Backup restaurado" na atividade.

Se o pacote trouxe um token diferente do atual, a tela avisa e pede para entrar de novo com ele.

## Pela linha de comando

Para quando a interface não abre. Os comandos trabalham direto na pasta de dados (`SKYLE_DATA_DIR`).

```bash
skyle backup
skyle restaurar /caminho/do/pacote.zip
```

`skyle backup` funciona com o servidor no ar. `skyle restaurar` exige o servidor parado (ele confere `/health`) e pede a senha quando o pacote é criptografado (ou lê `SKYLE_SENHA_BACKUP`). Com Docker:

```bash
docker compose exec skyle skyle backup
docker compose stop skyle
docker compose run --rm skyle skyle restaurar /backups/skyle-20261020T030000Z-diario.zip
docker compose start skyle
```

## Formato do pacote

O formato é versionado e é a base da sincronização entre dispositivos da v2. Formato 1:

**Nome:** `skyle-AAAAMMDDTHHMMSSZ-<motivo>.zip`, com a data em UTC. Motivos: `manual`, `diario`, `inicializacao` e `antes-de-restaurar`.

**Pacote aberto** (modos excluir e incluir):

```text
manifest.json
skyle.db              cópia por VACUUM INTO, conferida por PRAGMA integrity_check
anexos/<arquivo>      os prints dos bugs
```

**Pacote criptografado:**

```text
manifest.json         só o necessário para abrir: formato, data, motivo e parâmetros da chave
pacote.bin            o pacote aberto inteiro, cifrado com AES-256-GCM
```

O cabeçalho do pacote criptografado entra como dado autenticado: alterar qualquer campo invalida o pacote.

**manifest.json:**

| Campo | Conteúdo |
| --- | --- |
| `formato` | Sempre `skyle-backup` |
| `versao_formato` | `1`. Um Skyle recusa pacotes de formato mais novo que o dele |
| `versao_skyle` | Versão do Skyle que fez o pacote |
| `schema` | Revisão das migrações do banco |
| `criado_em` | Data e hora em UTC |
| `motivo` | Por que o pacote foi feito |
| `segredos` | `excluir`, `criptografar` ou `incluir` |
| `contagens` | Workspaces, projetos, cards, eventos e anexos |
| `arquivos` | Caminho, tamanho e sha256 de cada arquivo |
| `criptografia` | Só no criptografado: `AES-256-GCM`, `scrypt`, `n`, `r`, `p`, `sal` e `nonce` |

Exemplo (pacote sem segredos):

```json
{
  "formato": "skyle-backup",
  "versao_formato": 1,
  "versao_skyle": "0.11.0",
  "schema": "0017",
  "criado_em": "2026-10-20T03:00:00+00:00",
  "motivo": "diario",
  "segredos": "excluir",
  "contagens": { "workspace": 2, "projeto": 5, "card": 70, "evento": 900, "anexos": 3 },
  "arquivos": [
    { "caminho": "skyle.db", "tamanho": 40000000, "sha256": "…" },
    { "caminho": "anexos/3f2a….png", "tamanho": 120000, "sha256": "…" }
  ]
}
```

Limite atual: o pacote é montado em memória, o que vai bem até algumas centenas de megabytes.
