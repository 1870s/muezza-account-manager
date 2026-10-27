<div align="center">

<img src="assets/muezza-mark.png" width="96" alt="muezza">

<h1>muezza account manager</h1>

<p>A modern Steam account manager for Windows — switch between dozens of Steam accounts in one click, without passwords or Steam Guard.</p>

<a href="https://muezza.at/">muezza.at</a>

<br><br>

<img src="assets/screenshot.png" width="900" alt="Muezza: account cards with CS2 ranks, an account tooltip with stats and a note, and the settings panel">

<sub>Sample data — the names and IDs in the screenshot are made up.</sub>

</div>

---

Muezza manages a large collection of Steam accounts through their refresh tokens. It signs any account in instantly from a saved session and adds it alongside the accounts already on the machine — it never wipes what's there.

Muezza is a modified version of **[WareStore](https://github.com/bet3rd/warestore)** by bet3rd (GPL-3.0-or-later), rebranded and extended in October 2026. See [CHANGELOG.md](CHANGELOG.md) for everything that changed.

## Features

- **One-click switching** — double-click a card or press `Alt`+`Enter`.
- **Add accounts four ways** — click the **+** tile to sign in through Steam itself (password and Steam Guard go into Steam, Muezza saves the session), paste a token, bulk-import a list, or pick up the sessions Steam already remembers.
- **Import from TcNo Account Switcher** — *Settings → Migration* previews every account TcNo knows, restores the ones Steam still has a session for (no new sign-in), carries over TcNo's notes and avatars, and never changes TcNo's data.
- **Account check** — one invisible sign-in reads CS2 stats (Prime, level, Premier, Wingman, cooldown), copies your weapon loadout and clears Workshop subscriptions. Each step can be turned off.
- **All CS2 medals** — service medals, operation and Premier coins, pins and trophies from the profile *and* the inventory, confirmed against a public item catalog (nothing is guessed).
- **CS2 at a glance** — rank badges, cooldown countdowns, bans, friend code and notes on every card.
- **CS2 config cloning** — binds, crosshair, video settings and loadout from a source account.
- **Dark violet design** — any accent colour you like, sharp at every Windows display scale, optionally hidden from screen capture.

## Privacy & safety

- **No passwords, no server of its own.** Sessions only ever go to Steam. The vault is encrypted with Windows DPAPI, or AES-256-GCM behind an optional master password with a recovery code.
- **Crash-safe storage.** Every file is written atomically; the vault, settings and metadata keep a last-good `.bak` that is used automatically if the main file is ever damaged, and a vault that can't be read is never overwritten.
- **Backups of Steam's files.** Before Muezza first changes `loginusers.vdf`, `config.vdf`, `local.vdf` or an account's `localconfig.vdf` / `sharedconfig.vdf` in a session, a copy goes to `%APPDATA%\Muezza Account Manager\backups\steam` (newest 10 per file).
- **Redacted logs.** Tokens, API keys and session cookies are masked in the log panel and the log file.

Network calls go to Steam and GitHub (the medal catalog and its images) only. Update checks stay off until Muezza has its own update feed.

## Installation

Requirements: **Windows 10 or 11 (64-bit)** and [uv](https://docs.astral.sh/uv/) (`powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`).

```bat
git clone https://github.com/1870s/muezza-account-manager.git
cd muezza-account-manager
uv sync
```

Start it with a double-click on **`Muezza starten.bat`** (asks for admin rights — switching accounts edits Steam's files and restarts Steam), or from a terminal run as administrator:

```bat
uv run muezza
```

### Building the installer

`scripts\build.bat` builds `dist\MuezzaSetup.exe` (PyInstaller + [Inno Setup 6](https://jrsoftware.org/isinfo.php)). It installs to `Program Files\Muezza` and never touches an existing WareStore installation.

## Coming from WareStore

On first start Muezza **copies** `%APPDATA%\SteamLoginTool_CLI` to `%APPDATA%\Muezza Account Manager` (checked file by file) and leaves the original folder untouched as a backup. Your vault, master password, settings and account data keep working; WareStore's default red accent becomes violet once (a colour you picked yourself stays).

## Development

```bat
uv run pytest
```

The code follows a layered layout under `src/muezza/`:

| Layer | What lives there |
| --- | --- |
| `domain/` | Pure logic — account records, JWT parsing, VDF patching, the login service |
| `application/` | Use cases — controller, account check, TcNo import, view models |
| `infrastructure/` | Steam files/registry/processes, the CS2 Game Coordinator, encrypted persistence, importers |
| `presentation/` | The PyQt5 UI — window, panels, account cards, dialogs, theme |

See [CONTRIBUTING.md](CONTRIBUTING.md) for more.

## License

GPL-3.0-or-later — see [LICENSE](LICENSE). Copyright © 2026 bet3rd (WareStore) and muezza (modifications).

<sub>Not affiliated with, endorsed by, or sponsored by Valve Corporation. Steam and Counter-Strike are trademarks of Valve Corporation.</sub>
