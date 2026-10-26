# Changelog

## Muezza 1.0 — 2026-10-26

First release of Muezza, a modified version of [WareStore](https://github.com/bet3rd/warestore)
3.5 by bet3rd (GPL-3.0-or-later).

### New
- **Renamed to Muezza** with a dark violet design (after [muezza.at](https://muezza.at/)):
  new palette, gradient buttons, accent-aware logo and wordmark, custom check marks,
  hover glow on cards, new icon and installer graphics. Accent presets: Violet, Indigo,
  Rose, Teal, Amber, Crimson.
- **TcNo Account Switcher import** (Settings → Migration): preview of every Steam account
  TcNo knows; accounts Steam still has a session for are restored without signing in;
  TcNo's notes, persona names and avatars are carried over where Muezza has none.
- **Account notes** shown in the card tooltip.
- **All CS2 medals**: the account check now also reads the inventory (service medals,
  coins, pins, trophies) and the featured medal, confirmed against the item catalog.
- **About** section with the website and the WareStore credit.

### Data safety
- Data folder is now `%APPDATA%\Muezza Account Manager`; WareStore's folder is copied
  (verified) on first start and left untouched.
- The token vault is never overwritten after a failed read (a locked or unreadable vault
  used to be replaced by a near-empty one on the next save).
- Vault, settings and metadata keep a last-good `.bak` and fall back to it automatically.
- Token writes are serialized across threads (concurrent saves could lose accounts).
- Setting / removing the master password is crash-safe; an interrupted change is repaired
  on the next start.
- Copies of Steam's own files are kept before Muezza changes them.
- A damaged `localconfig.vdf` is no longer rebuilt from scratch (that erased every other
  per-account Steam setting); all `localconfig.vdf` writes are atomic.

### Fixes
- Only the medals picked for the profile showcase were shown; the featured medal was ignored.
- Update dialog ran `os.system(f"start {url}")` with a URL from the network (command
  injection); links now open as URLs, https only.
- Update check froze the window up to 15 s; versions were compared as text (3.10 < 3.9).
  Update checks are off until Muezza has its own feed (WareStore's would offer to replace it).
- Refreshing the cards decrypted the vault twice and re-read metadata twice per card on the
  UI thread; now once per refresh.
- An exception in a background thread or slot could close the app (PyQt5 aborts by default);
  errors are now logged and the app keeps running. Status refresh and bulk import always finish.
- Switching waited a fixed 1.5 s for Steam to exit; it now waits until Steam is really gone
  (up to 10 s), so a slow shutdown can't undo the switch.
- JWT payloads are decoded as base64url (latent: today's Steam tokens didn't trigger it).
- The single-instance socket failing to bind no longer prevents startup.
- Log panel and log file mask tokens, API keys and session cookies.
- "Remove expired tokens on refresh" now says that it also removes token-less accounts from
  Steam's login list.

---

Earlier per-release notes for WareStore are on its
[Releases](https://github.com/bet3rd/warestore/releases) page.
