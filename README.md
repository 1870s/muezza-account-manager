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

### Accounts

- **One-click switching** — double-click a card or press `Alt`+`Enter`; `↑` / `↓` move the selection, `Esc` clears it. Steam comes back signed in as *Invisible*, with Remote Play streaming off.
- **Add accounts five ways** — click the **+** tile to sign in through Steam itself (password and Steam Guard go into Steam, Muezza saves the session), paste a token (`username----eyJ…` or a bare JWT), bulk-import a list or a file (*Settings → Bulk Import*), pick up the sessions Steam already remembers, or import from TcNo.
- **Import from TcNo Account Switcher** — *Settings → Migration* previews every account TcNo knows, restores the ones Steam still has a session for (no new sign-in), carries over TcNo's notes and avatars, and never changes TcNo's data.
- **Search, filter, tag** — search by username or persona name; filter by colour tag, CS2 tier (Premier, Prime, non-Prime), *no cooldown* and *no bans*; give accounts one of six colour tags.
- **Work on many at once** — `Ctrl`+click several cards to check, tag, put on cooldown, export or delete them together.
- **Cooldowns** — 20 hours, 7, 31 or 181 days or a custom time, with a countdown on the card and a tray notification when it ends.
- **Right-click menu** — re-login with the saved token, copy the username or friend code, export tokens to the clipboard or a file, open the Steam profile.
- **Add account only** — writes the login and sets it as the next account without relaunching Steam.

### CS2

- **Account check** — one invisible sign-in reads CS2 stats (Prime, level, Premier, Wingman, cooldown), copies your weapon loadout and clears Workshop subscriptions. It runs when a token is added; *right-click → CS2 → Check account* or the header button checks again. Each step can be turned off.
- **All CS2 medals** — service medals, operation and Premier coins, pins and trophies from the profile *and* the inventory, confirmed against a public item catalog (nothing is guessed). The medal pill on a card drops down all of them.
- **CS2 at a glance** — rank badges, cooldown countdowns, VAC / game / trade bans, Steam level, friend code and notes on every card. Ban badges need a free [Steam Web API key](https://steamcommunity.com/dev/apikey) (*Settings → Account Checks*).
- **CS2 config cloning** — mark one account as the config source (*right-click → CS2*), then *Override config + loadout* copies its binds, crosshair, video settings and loadout onto others. Optionally turns Steam Cloud off for CS2 on those accounts, so Steam doesn't restore their old config on the next launch.
- **Open CS2 on login** — with your own launch options (e.g. `-nojoy -high`).

### Window

- **Dark violet design** — six accent presets (Violet, Indigo, Rose, Teal, Amber, Crimson) or any colour you like, and an interface scale of 100–200 % on top of Windows' own.
- **Out of sight when you want it** — hidden from screen capture (Discord, OBS) by default, close to tray, and the taskbar button can be hidden (optionally from `Alt`+`Tab` too).
- **Live log panel** — the `▤` button shows what Muezza is doing, with tokens masked.

### Maintenance

- **Clean unused Steam data** — Steam keeps a `userdata` folder for every account that ever signed in; Muezza removes the ones no longer in the login list and frees the disk space.
- **Remove expired tokens** — optional, on every refresh; a copy of `loginusers.vdf` is kept first.

### Optional HWID spoofer

Not included. *Settings → Startup → Install spoofer* downloads `injector.exe` and `hardware_pool.json` from bet3rd's [steam_hwid_spoofer](https://github.com/bet3rd/steam_hwid_spoofer) into the data folder. With *Run HWID spoofer on login* on, Steam is started through the injector on every switch. Each account keeps its own hardware profile; *right-click → Reset HWID* gives it a new one.

## Privacy & safety

- **No passwords, no server of its own.** Sessions only ever go to Steam. The vault is encrypted with Windows DPAPI, or AES-256-GCM behind an optional master password with a recovery code (*Settings → Security*).
- **Crash-safe storage.** Every file is written atomically; the vault, settings and metadata keep a last-good `.bak` that is used automatically if the main file is ever damaged, and a vault that can't be read is never overwritten.
- **Backups of Steam's files.** Before Muezza first changes `loginusers.vdf`, `config.vdf`, `local.vdf` or an account's `localconfig.vdf` / `sharedconfig.vdf` in a session, a copy goes to `%APPDATA%\Muezza Account Manager\backups\steam` (newest 10 per file).
- **Redacted logs.** Tokens, API keys and session cookies are masked in the log panel and the log file.

Network calls go to Steam (sign-in, the CS2 Game Coordinator, the Web API, profiles, avatars and medal icons) and to GitHub: the public medal catalog ([ByMykel/CSGO-API](https://github.com/ByMykel/CSGO-API)) and — only if you install it — the HWID spoofer. Update checks stay off until Muezza has its own update feed.

## Your data

Everything Muezza stores lives in `%APPDATA%\Muezza Account Manager` — never in the program or repository folder:

| Path | What it holds |
| --- | --- |
| `tokens.json` | The encrypted token vault |
| `account_metadata.json` | Notes, persona names, colour tags, cooldowns, CS2 stats |
| `settings.json` | Your settings |
| `avatars\`, `cache\` | Steam avatars, the medal catalog and its icons |
| `backups\` | Copies of Steam's files (see above) |
| `logs\muezza.log` | The log file, with secrets masked |
| `bin\` | The HWID spoofer, if installed |

Set the `MUEZZA_DATA_DIR` environment variable to use a different folder. The uninstaller asks before it deletes this folder.

> When you run Muezza **from source** and install the spoofer, `injector.exe`, `hardware_pool.json` and `profiles.json` land in the repository root instead. They're in `.gitignore`, so they never get committed.

## Installation

Requirements: **Windows 10 or 11 (64-bit)**, **Steam**, administrator rights (switching accounts edits Steam's files and restarts Steam) and [uv](https://docs.astral.sh/uv/), which fetches Python 3.12 for you. Install uv with `scripts\install-uv.bat` or:

```bat
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Then:

```bat
git clone https://github.com/1870s/muezza-account-manager.git
cd muezza-account-manager
uv sync
```

Start it with a double-click on **`Muezza starten.bat`** (asks for admin rights), or from a terminal run as administrator:

```bat
uv run muezza
```

`scripts\start-dev.bat` does both steps (`uv sync`, then start) in the current terminal.

### Building the installer

`scripts\build.bat` builds the app folder `dist\Muezza\` (PyInstaller) and the installer `dist\MuezzaSetup.exe` ([Inno Setup 6](https://jrsoftware.org/isinfo.php) — `winget install JRSoftware.InnoSetup`). The installer puts Muezza in `Program Files\Muezza` and never touches an existing WareStore installation. `scripts\start.bat` starts the built app.

## Coming from WareStore

On first start Muezza **copies** `%APPDATA%\SteamLoginTool_CLI` to `%APPDATA%\Muezza Account Manager` (checked file by file) and leaves the original folder untouched as a backup. Your vault, master password, settings and account data keep working; WareStore's default red accent becomes violet once (a colour you picked yourself stays).

## Development

```bat
uv run pytest
```

(or `scripts\test.bat`). The code follows a layered layout under `src/muezza/`:

| Layer | What lives there |
| --- | --- |
| `domain/` | Pure logic — account records, JWT parsing, VDF patching, the login service |
| `application/` | Use cases — controller, account check, TcNo import, view models |
| `infrastructure/` | Steam files/registry/processes, the CS2 Game Coordinator, encrypted persistence, importers |
| `presentation/` | The PyQt5 UI — window, panels, account cards, dialogs, theme |

See [CONTRIBUTING.md](CONTRIBUTING.md) for more.

## License

GPL-3.0-or-later — see [LICENSE](LICENSE). Copyright © 2026 bet3rd (WareStore) and muezza (modifications).

Muezza comes without any warranty. Using several accounts, and especially spoofing hardware IDs, can go against Steam's Subscriber Agreement — use it at your own risk.

<sub>Not affiliated with, endorsed by, or sponsored by Valve Corporation. Steam and Counter-Strike are trademarks of Valve Corporation.</sub>
