# Desktop app

[Português (Brasil)](../desktop.md) · English

The desktop app is the same Skyle in a native window: the compiled interface, the API server and MCP run in the same process, at `127.0.0.1:8420`, with a tray icon. Presence hooks, MCP, endpoints and token are the same as in Docker, so agents do not notice the switch.

There are installers for Windows, macOS and Linux, built by GitHub Actions for each version, and an update notice inside Skyle itself. Docker keeps working as before. The installers are not code-signed yet; until then, the system may show a warning the first time you open Skyle (see [Install](#install)).

- [Requirements](#requirements)
- [Install](#install)
- [Migrate from Docker using the installer](#migrate-from-docker-using-the-installer)
- [Use](#use)
- [Updates](#updates)
- [Folders and data](#folders-and-data)
- [Uninstall](#uninstall)
- [Back to Docker](#back-to-docker)
- [Common problems](#common-problems)
- [Build from source](#build-from-source)
- [Nuitka](#nuitka)

## Requirements

| System | Requirements |
| --- | --- |
| Windows 10 or 11 (x64) | **Microsoft Edge WebView2 Runtime**, which ships with Windows 11 and most updated Windows 10 installs. If it is missing, Skyle says so and offers to open [Microsoft's official page](https://developer.microsoft.com/microsoft-edge/webview2/). |
| macOS 12 or newer (Apple Silicon) | Nothing beyond the system: the window uses macOS WebKit. |
| Linux x86_64 with a graphical session | The system's **GTK 3** and **WebKitGTK 4.1**, and a distribution with glibc 2.39 or newer (Ubuntu 24.04, Fedora 40 or equivalent). If something is missing, Skyle shows the install command for Debian/Ubuntu, Fedora and Arch. |

The Linux commands, if Skyle reports that GTK or WebKitGTK is missing:

```bash
sudo apt install gir1.2-gtk-3.0 gir1.2-webkit2-4.1     # Debian/Ubuntu
sudo dnf install gtk3 webkit2gtk4.1                     # Fedora
sudo pacman -S gtk3 webkit2gtk-4.1                      # Arch
```

## Install

Download the file for your system from Skyle's releases page. Each release has a `SHA256SUMS` file; to check the download by hand, compare the file's checksum with its line (`certutil -hashfile <file> SHA256` on Windows, `shasum -a 256 <file>` on macOS, `sha256sum <file>` on Linux).

- **Windows:** `Skyle-<version>-windows-x64-setup.exe`. Installs for your user only, without administrator rights, in `%LOCALAPPDATA%\Programs\Skyle`, with a Start menu shortcut. Without a signature, SmartScreen may show "Windows protected your PC": click **More info › Run anyway**.
- **macOS:** `Skyle-<version>-macos-arm64.dmg`. Open the `.dmg` and drag Skyle to **Applications**. Without a signature, the first launch is blocked: open **System Settings › Privacy & Security** and click **Open Anyway** (or right-click Skyle and choose **Open**).
- **Linux:** `Skyle-<version>-linux-x86_64.AppImage`. Keep the file in a fixed place (for example, `~/Applications`), make it executable with `chmod +x Skyle-*.AppImage` and open it. Updates replace the file in the same place.

Installing or updating never touches the data folder (see [Folders and data](#folders-and-data)).

## Migrate from Docker using the installer

The migration uses the `.zip` backup package (format 1, see [backup](backup.md)) and keeps the access token, so hooks and MCP keep working without changes. Nothing here deletes the Docker volume, so you can go back at any step.

**Prepare**

1. In the Docker Skyle, open **Settings › Backup** and click **Back up now**. Write down the package's card count.
2. Check that the user variable `SKYLE_TOKEN` exists (hooks and MCP use it). You will need its value if the package was made without secrets, which is the default.
3. Download the installer for your system and check its SHA-256 (see [Install](#install)).

**Switch**

4. In the `docker-compose.yml` folder, stop the container **without `-v`**, so the `skyle-dados` volume is kept:

   ```bash
   docker compose down
   ```

   Check with `docker ps` that the `skyle` container is gone. The desktop app needs port 8420 free; with the container running, it warns and does not open.
5. Run the installer. At the end, leave **Open Skyle** checked.
6. The window opens already signed in, on the home screen, with **Import from a Skyle backup**. Pick the package from step 1 and click **Import**.
   - Package **without secrets**: Skyle asks for the **old token**; paste the value of `SKYLE_TOKEN`.
   - **Encrypted** package: enter the backup password.
   - Package **with secrets**: the package's token is kept.
7. Check the summary: the card count must match step 1. Projects that had a folder now use the native path (what was `/projetos/...` becomes your computer's path). Click **Open Skyle**.

**Configure**

8. In **Settings › Folders**, choose the projects root folder, the Claude Code transcripts, the Codex sessions, the ai-memory logs (if you use it) and the backup folder (the one Docker used works). Save and click **Restart the server now**.
9. In **Settings › About**, check that the mode is **Desktop app** and the version is the installed one.
10. In the tray, turn on **Start with the system**: Skyle then starts by itself at login, in the tray only, from the installed path.

**Check the agents**

11. In an agent (Claude Code or Codex), call any Skyle tool: it answers without asking for a new token. With the agent working, presence shows on the home screen.
12. In **Settings › Backup**, click **Back up now** and check the new package in the backup folder.

The import is only accepted on a desktop app with no data yet. To replace all data later, use **Settings › Backup › Restore**, which first keeps a copy of the current state.

## Use

- **Window and tray.** Skyle's icon sits in the notification area (on macOS, in the menu bar), with **Open Skyle**, **Start with the system** and **Quit**; when there is a new version, **Update to X** also shows up. Closing the window only hides it: the server stays up, because the agents' MCP and hooks depend on it. Only **Quit** stops everything.
- **Single instance.** Opening Skyle again brings the existing window to the front instead of opening another one.
- **Start with the system.** Turns on and off without administrator rights, for your user only: on Windows, the `Skyle` value in `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run`; on macOS, `~/Library/LaunchAgents/io.skyle.desktop.plist`; on Linux, `~/.config/autostart/skyle.desktop`. The command points to the installed executable (on Linux, the AppImage file) and is rewritten every time Skyle opens, so it stays right after an update. Skyle opens straight to the tray.
- **Token.** The window signs in by itself, without pasting the token: the app hands it to the interface, which is why "Sign out of this browser" does not show on the desktop. Agents keep using the `SKYLE_TOKEN` variable. To change the token, use **Settings › Access token › Generate new token**: the window switches to the new one right away.
- **Port 8420.** The desktop app always uses `127.0.0.1:8420`. If it is taken, it shows who is using it (for example, the Skyle container) and how to fix it, and does not open. It never switches ports by itself, because hooks and MCP point to it.

## Updates

Once a day, Skyle checks the latest release through GitHub's public API, without a token. The check uses a cache and ETag (a "nothing changed" answer does not count against the request limit) and, if the limit runs out, waits until the time GitHub reports.

- **Notice.** When there is a new version, the dashboard shows a notice with the version and what's new from the CHANGELOG section, and the tray shows a notification. **Not now** hides the notice for that version.
- **Update.** Nothing is downloaded or installed without your click. When you click **Update**, Skyle:
  1. downloads the installer for your system, only from `github.com`, `objects.githubusercontent.com` and `release-assets.githubusercontent.com`, over HTTPS, without following redirects to other domains;
  2. checks the SHA-256 against the same release's `SHA256SUMS`; if it does not match, it deletes the file, tells you and installs nothing;
  3. makes a backup in the current format (`skyle-...-antes-de-atualizar.zip`);
  4. on Windows, closes the server and the window, runs the installer silently and opens Skyle again; on Linux, replaces the AppImage in the same place and opens it again; on macOS, opens the checked `.dmg` with instructions (quit from the menu bar, drag to **Applications** replacing the old one and open it).
- **Settings › Updates.** Turns the check on and off, includes pre-releases (test versions; the default is the stable channel only), checks now and chooses the repository checked (empty = the official one). While the repository is not public or does not answer, you see "Update check unavailable", without an error.
- **Settings › About** shows the installed version, the mode (desktop or Docker), the last check and the release link.
- **Docker.** The notice shows up the same way, but instead of the button it shows the commands to update the image, in the repository folder: `git pull` and `docker compose up -d --build`. The data volume is kept.

### Safe migrations

When a new version needs to update the database, Skyle first makes a full backup (`skyle-...-antes-de-migrar.zip`, in the backup folder) and a copy of the database in `backups/`. If the migration fails, the database goes back exactly to how it was and Skyle does not open, so it never works with half-updated data. The message shows the error, where the backup is and how to continue:

1. reinstall the version you were using (releases page);
2. open it: your data is still there. If anything is missing, use **Settings › Backup › Restore** and pick the package shown.

The details are in `migracao-falhou.json` and in `logs/skyle.log`, in the data folder. On Docker, the same explanation goes to the container log.

## Folders and data

The database, attachments, backups (when no backup folder is chosen) and logs live in the system user's data folder, separate from the program folder:

| System | Data folder | Program |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\Skyle` | `%LOCALAPPDATA%\Programs\Skyle` |
| macOS | `~/Library/Application Support/Skyle` | `/Applications/Skyle.app` |
| Linux | `~/.local/share/Skyle` (or `$XDG_DATA_HOME/Skyle`) | the AppImage file |

The data folder shows in **Settings › About**, with a button to open it. The log is `logs/skyle.log`, inside it.

In **Settings › Folders** you choose, with full paths on this computer:

- the **projects root folder** (Skyle reads git and creates project files only inside it);
- the **usage sources**: Claude Code transcripts (the `projects` folder inside `.claude`), Codex sessions (only `.codex/sessions`, never the whole `.codex`, which holds your login) and, if you use it, the ai-memory logs;
- the **backup folder**, ideally on another disk or in a synced folder.

There is no path conversion: the desktop app reads and opens in the editor the same path. Folders are kept in `desktop.json`, in the data folder, outside the database: a backup does not carry one machine's paths to another. After saving, click **Restart the server now**; the server comes back in a few seconds, on the same port, without closing the app.

Nothing changes on Docker: folders still come from `.env` (`SKYLE_PASTA_PROJETOS`, `SKYLE_FONTE_*` and `SKYLE_PASTA_BACKUP`).

## Uninstall

- **Windows:** **Windows Settings › Apps › Skyle › Uninstall** (or the uninstaller shortcut). The uninstaller waits for Skyle to close, removes the program and "Start with the system", and asks whether to **keep your data**. "Yes" is the default: the `%LOCALAPPDATA%\Skyle` folder stays and a new install uses it. Only "No" deletes the folder. A silent uninstall (`/VERYSILENT`) always keeps the data.
- **macOS:** turn off **Start with the system** in the menu bar, use **Quit** and move Skyle from **Applications** to the Trash. Data stays in `~/Library/Application Support/Skyle` until you delete it.
- **Linux:** turn off **Start with the system**, use **Quit** and delete the AppImage file. Data stays in `~/.local/share/Skyle`.

## Back to Docker

1. In the desktop app, make a backup in **Settings › Backup › Back up now**.
2. Turn off **Start with the system** in the tray and use **Quit**.
3. Start the container again, in the `docker-compose.yml` folder:

   ```bash
   docker compose up -d
   ```

   The kept volume comes back with the data from before the migration. To also bring what changed on the desktop, restore the backup from step 1 in **Settings › Backup › Restore**. Project paths are converted back to `/projetos/...` from the `.env` root folder.

## Common problems

- **"Port 8420 is already used by another Skyle"**: the container is still running. Run `docker compose down` (without `-v`) and open Skyle again.
- **"Port 8420 is in use by ..."**: another program took the port. Close it; Skyle does not switch ports.
- **"WebView2 is missing"** (Windows): install the runtime from Microsoft's official page and open Skyle again.
- **"A system component is missing"** (Linux): install GTK and WebKitGTK with the command shown (see [Requirements](#requirements)). Without a graphical session, use the server with `python -m skyle`.
- **"The database update failed"**: see [Safe migrations](#safe-migrations).
- **"Update check unavailable"**: the repository checked is not public or did not answer. It is not an error; Skyle tries again later.
- **The window does not show up**: Skyle may be in the tray only (for example, started with the system). Click the icon or open Skyle again.
- **The server did not start**: see `logs/skyle.log` in the data folder.
- **Testing the executable with the container running**: the `SKYLE_PORT` variable changes the port for tests only, together with `SKYLE_DATA_DIR` pointing to a temporary folder. Agents keep pointing to 8420.

## Build from source

At the repository root, with the backend environment (Python 3.12 or newer and Node.js 24, as in the [development guide](desenvolvimento.md)):

```bash
cd backend
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[desktop,empacotar]"   # macOS/Linux: .venv/bin/python
cd ..
backend/.venv/Scripts/python scripts/empacotar_desktop.py
backend/.venv/Scripts/python scripts/empacotar_desktop.py --instalador --versao 1.3.0
```

The script builds the interface (`npm run build`), draws the icon from `docs/marca/skyle-mark.svg` and runs PyInstaller in **folder mode** (`onedir`): the result goes to `dist/desktop/Skyle/` (on macOS, also `dist/desktop/Skyle.app`). With `--instalador`, it builds the system installer in `dist/instaladores/`: Inno Setup 6 on Windows (`ISCC` on the PATH or in the `ISCC` variable), `hdiutil` on macOS and `appimagetool` on Linux (on the PATH or in the `APPIMAGETOOL` variable). Use `--sem-interface` to reuse an already built `frontend/dist`. On Linux, install PyGObject first (`pip install PyGObject pycairo`, with `libgirepository-2.0-dev` and `libcairo2-dev`).

Why folder mode: single-file mode (`--onefile`) extracts everything to a temporary folder on every launch, which triggers more antivirus false positives and makes launching slow. UPX is off for the same reason.

The `.github/workflows/desktop.yml` workflow does the same on the three systems: on a project tag (`vX.Y.Z`, or `vX.Y.Z-suffix` for a pre-release) it publishes the Release with the three installers, the notes from the CHANGELOG section (`scripts/notas_da_release.py`) and `SHA256SUMS`; on a pull request, it only builds the installers to validate the build.

To test without building the executable: `python -m skyle.desktop`. To test the updater without network, there is a fake release in `backend/tests/release_falsa.py`; point Skyle to it with `SKYLE_ATUALIZACAO_TESTE=http://127.0.0.1:<port>` (local addresses only).

## Nuitka

[Nuitka](https://nuitka.net/) compiles Python to C and is the alternative to PyInstaller if an antivirus complains about the executable. It was tested on Windows. PyInstaller in folder mode is still the packager for the installers. The definitive fix for antivirus and system warnings is code signing, which is still pending.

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
