<div align="center">

<img src="assets/muezza-mark.png" width="96" alt="muezza">

<h1>muezza</h1>

<p>A modern Steam account manager — switch between dozens of Steam accounts in one click, without passwords or Steam Guard.</p>

<a href="https://muezza.at/">muezza.at</a>

</div>

---

Muezza is a Windows desktop app for managing a large collection of Steam accounts through their refresh tokens. It signs any account in instantly from a saved session and adds it alongside the accounts already on the machine — it never wipes what's there.

Muezza is a modified version of **[WareStore](https://github.com/bet3rd/warestore)** by bet3rd (GPL-3.0-or-later), rebranded and extended on 2026-10-26. See [CHANGELOG.md](CHANGELOG.md) for what changed.

## Features

- **One-click switching** — double-click a card or press `Alt`+`Enter`.
- **Add accounts three ways** — paste a token, bulk-import a list, or pick up the sessions Steam already remembers.
- **Import from TcNo Account Switcher** — Settings → Migration shows every account TcNo knows, restores the ones Steam still has a session for (no new sign-in), carries over TcNo's notes and avatars, and never changes TcNo's data.
- **Account check** — one invisible sign-in reads CS2 stats (Prime, level, Premier, Wingman, cooldown), copies your weapon loadout and clears Workshop subscriptions. Each step can be turned off.
- **All CS2 medals** — service medals, operation and Premier coins, pins and trophies from the profile *and* the inventory, confirmed against a public item catalog (nothing is guessed).
- **CS2 at a glance** — rank badges, cooldown countdowns, bans, friend code and notes on every card.
- **CS2 config cloning** — binds, crosshair, video settings and loadout from a source account.
- **Dark violet design** — pick any accent colour; follows Windows' display scale on every monitor; can hide from screen capture.

## Privacy & safety

- **No passwords, no server of its own.** Sessions only ever go to Steam. The vault is encrypted with Windows DPAPI, or AES-256-GCM behind an optional master password with a recovery code.
- **Crash-safe storage.** Every file is written atomically; the vault, settings and metadata keep a last-good `.bak` that is used automatically if the main file is ever damaged; a vault that can't be read is never overwritten.
- **Backups of Steam's files.** Before Muezza first changes `loginusers.vdf`, `config.vdf`, `local.vdf` or an account's `localconfig.vdf` / `sharedconfig.vdf` in a session, a copy goes to `%APPDATA%\Muezza Account Manager\backups\steam` (newest 10 per file).
- **Redacted logs.** Tokens, API keys and session cookies are masked in the log panel and log file.

Network calls go to Steam, GitHub (the medal catalog and its images) and nothing else. Update checks are off until Muezza has its own update feed.

## Coming from WareStore

On first start Muezza **copies** `%APPDATA%\SteamLoginTool_CLI` to `%APPDATA%\Muezza Account Manager` (checked file by file) and leaves the original folder untouched as a backup. Your vault, master password, settings and account data keep working; WareStore's default red accent becomes violet once (a colour you picked yourself stays).

## Running from source

Requires Windows 10/11 and [uv](https://docs.astral.sh/uv/).

```bat
uv sync
uv run muezza
```

Or double-click **`Muezza starten.bat`** (asks for admin rights, which switching needs). Tests: `uv run pytest`. Installer: `scripts\build.bat` (needs Inno Setup 6).

## License

GPL-3.0-or-later — see [LICENSE](LICENSE). Copyright © 2026 bet3rd (WareStore) and muezza (modifications).

<sub>Not affiliated with, endorsed by, or sponsored by Valve Corporation. Steam and Counter-Strike are trademarks of Valve Corporation.</sub>
