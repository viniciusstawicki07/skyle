# Local backup

English · [Português (Brasil)](../backup.md)

Skyle packages its SQLite database and bug attachments in a `.zip`, with sha256 verification. Use **Settings › Backup** to configure the destination, schedule and secrets policy, create packages and restore them.

## Destination and schedule

With Docker, set `SKYLE_PASTA_BACKUP` in `.env` to a host folder, preferably on another disk or in a synced folder. Run `docker compose up -d` after changing it. The folder is mounted at `/backups`. Without it, packages remain at `/data/backups` on the same volume as the data; losing that volume loses the backups too.

Without Docker, set `SKYLE_BACKUP_DIR`; the fallback is `backups/` inside the data directory.

Backups run daily at the chosen time (default 03:00 in the browser timezone saved with the settings), at startup when the last successful backup is over 24 hours old, or when requested. Set `SKYLE_BACKUP_AUTOMATICO=0` to disable automatic backups.

Retention keeps the newest package in each of the last 7 days, 4 weeks and 6 months with backups, at most 17 distinct packages. The latest valid package always remains. Unreadable packages are not automatically deleted. A home-page chip warns of failures, no backup or a backup older than 48 hours.

## Secrets

| Policy | Contents | Restore behavior |
| --- | --- | --- |
| Exclude secrets (default) | No Skyle/GitHub/GitLab tokens | Keeps this machine's tokens |
| Encrypt with password | Entire package encrypted, including tokens | Requires the password; restores package tokens |
| Include unencrypted | Tokens in plain text | Restores package tokens |

Encryption uses AES-256-GCM with a scrypt-derived key. For unattended daily backups, the password is stored in this machine's Skyle database, never returned by the API or included in packages. Keep a separate copy of the password. Backup settings, password and last-backup state remain local and are not restored from a package.

## Restore

Select a listed package or upload a file and confirm. Skyle validates the manifest, hashes, encryption and database integrity, rejects unknown newer schemas, migrates older supported schemas, backs up the current state, pauses background work, replaces the database/attachments and resumes. A changed restored token requires signing in again.

CLI recovery uses the data directory directly:

```sh
skyle backup
skyle restaurar /path/to/package.zip
```

Backup can run while the server is up. CLI restore requires it stopped and checks `/health`; encrypted packages prompt for a password or read `SKYLE_SENHA_BACKUP`.

```sh
docker compose exec skyle skyle backup
docker compose stop skyle
docker compose run --rm skyle skyle restaurar /backups/skyle-20261101T030000Z-diario.zip
docker compose start skyle
```

Old development SQLite copies (`fase*.sqlite`, `antes-*.sqlite`) directly in the data directory's `backups` folder are listed separately. Removal needs explicit confirmation of the current list. It never removes .zip packages, follows symlinks or deletes files outside that folder. Opening settings does not remove files.

## Package format

Format version 1 uses UTC filenames `skyle-YYYYMMDDTHHMMSSZ-<reason>.zip`. Reasons remain `manual`, `diario`, `inicializacao`, `antes-de-restaurar` in every interface language.

Plain packages contain `manifest.json`, `skyle.db` and `anexos/<file>`. Encrypted packages contain a minimal authenticated `manifest.json` and `pacote.bin`. Changing the encryption header invalidates the package.

Manifest fields remain `formato`, `versao_formato`, `versao_skyle`, `schema`, `criado_em`, `motivo`, `segredos`, `contagens`, `arquivos` and optional `criptografia`. File records include path, size and sha256. Packages are currently assembled in memory, suitable for a few hundred megabytes.
