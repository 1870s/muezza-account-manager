# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd

import logging
import os
import time

from muezza.config.settings import STEAMID64_BASE
from muezza.domain.accounts.ports import TokenStore
from muezza.domain.accounts.services.token_parser import TokenParser
from muezza.domain.auth.jwt_service import SteamJwtService
from muezza.domain.steam.models import LoginUser
from muezza.domain.steam.ports import (
    PersonaPort,
    SteamCryptoPort,
    SteamProcessPort,
    SteamRegistryPort,
    VdfFilePort,
)
from muezza.domain.steam.services.vdf_patcher import VdfPatcher

logger = logging.getLogger(__name__)


class SteamLoginService:
    def __init__(
        self,
        *,
        process: SteamProcessPort,
        files: VdfFilePort,
        crypto: SteamCryptoPort,
        registry: SteamRegistryPort,
        persona: PersonaPort,
        tokens: TokenStore,
        jwt: SteamJwtService,
        parser: TokenParser,
        vdf: VdfPatcher | None = None,
    ) -> None:
        self._process = process
        self._files = files
        self._vdf = vdf or VdfPatcher()
        self._crypto = crypto
        self._registry = registry
        self._persona = persona
        self._tokens = tokens
        self._jwt = jwt
        self._parser = parser

    @property
    def process(self) -> SteamProcessPort:
        return self._process

    def list_accounts_from_steam(self) -> list[dict]:
        steam_dir = self._process.install_path()
        if not steam_dir:
            return []
        path = os.path.join(steam_dir, "config", "loginusers.vdf")
        return [user.to_dict() for user in self.parse_loginusers(path)]

    def parse_loginusers(self, path: str) -> list[LoginUser]:
        if not os.path.exists(path):
            return []
        try:
            data = self._files.read_vdf(path)
            accounts: list[LoginUser] = []
            for steamid, info in data.get("users", {}).items():
                if len(steamid) == 17 and steamid.startswith("76"):
                    accounts.append(
                        LoginUser(
                            steam_id=steamid,
                            account_name=info.get("AccountName", ""),
                            persona_name=info.get("PersonaName", ""),
                            timestamp=int(info.get("Timestamp", 0)),
                            most_recent=info.get("MostRecent", "0"),
                        )
                    )
            accounts.sort(key=lambda item: item.timestamp, reverse=True)
            return accounts[:200]
        except Exception as exc:
            logger.error(f"loginusers.vdf parse error: {exc}")
            return []

    def login_steam_ids(self) -> set[str]:
        """The COMPLETE set of SteamID64s in loginusers.vdf.

        Unlike `parse_loginusers` this is uncapped (no 200 display limit) and
        raises rather than swallowing errors — it backs the userdata-cleanup
        safety check, which must fail closed. Raises FileNotFoundError if Steam
        or loginusers.vdf is missing, or a parse error if the file is corrupt.
        """
        steam_dir = self._process.install_path()
        if not steam_dir:
            raise FileNotFoundError("Steam install path not found.")
        path = os.path.join(steam_dir, "config", "loginusers.vdf")
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        data = self._files.read_vdf(path)  # propagates parse errors on a corrupt file
        return {
            sid
            for sid in data.get("users", {})
            if len(sid) == 17 and sid.startswith("76")
        }

    def account_names_by_id32(self) -> dict[str, str]:
        """Map userdata folder id (SteamID32) -> account name.

        Sourced from config.vdf's Accounts table (which still lists long-gone
        accounts) with loginusers.vdf as a fallback, so a cleanup UI can show
        *which* accounts it would remove instead of opaque numeric folders.
        """
        names: dict[str, str] = {}
        steam_dir = self._process.install_path()
        if not steam_dir:
            return names

        def add(steam_id64: str, name: str) -> None:
            try:
                id32 = str(int(steam_id64) - STEAMID64_BASE)
            except (TypeError, ValueError):
                return
            if name:
                names.setdefault(id32, name)

        config_path = os.path.join(steam_dir, "config", "config.vdf")
        if os.path.exists(config_path):
            try:
                data = self._files.read_vdf(config_path)
                accounts = (
                    data.get("InstallConfigStore", {})
                    .get("Software", {})
                    .get("Valve", {})
                    .get("Steam", {})
                    .get("Accounts", {})
                )
                for name, info in accounts.items():
                    if isinstance(info, dict):
                        add(info.get("SteamID", ""), name)
            except Exception as exc:
                logger.warning(f"config.vdf name map failed: {exc}")

        try:
            loginusers = os.path.join(steam_dir, "config", "loginusers.vdf")
            for user in self.parse_loginusers(loginusers):
                add(user.steam_id, user.account_name)
        except Exception:
            pass
        return names

    def extract_tokens_from_steam(self, skip_expired: bool = False) -> int:
        steam_dir = self._process.install_path()
        if not steam_dir:
            return 0
        loginusers_path = os.path.join(steam_dir, "config", "loginusers.vdf")
        accounts = self.parse_loginusers(loginusers_path)
        if not accounts:
            return 0
        local_vdf = self._process.local_vdf_path()
        if not os.path.exists(local_vdf):
            return 0
        try:
            vdf_data = self._files.read_vdf(local_vdf)
            connect_cache = (
                vdf_data.get("MachineUserConfigStore", {})
                .get("Software", {})
                .get("Valve", {})
                .get("Steam", {})
                .get("ConnectCache", {})
            )
        except Exception as exc:
            logger.warning(f"local.vdf read error: {exc}")
            return 0
        if not connect_cache:
            return 0

        found: list[tuple[LoginUser, str]] = []
        for acc in accounts:
            token = self._cached_token(connect_cache, acc.account_name)
            if not token:
                continue
            if skip_expired and self._jwt.verify_expiry(token) < 0:
                # "Remove expired on refresh" is on: don't (re-)extract a dead
                # token. Otherwise it's re-added from ConnectCache on every
                # refresh, right before the purge removes it again — so removal
                # never sticks and the account's expired token keeps reappearing.
                continue
            found.append((acc, token))
        if not found:
            return 0

        counter = {"new": 0}

        def merge(saved: dict) -> bool:
            for acc, token in found:
                if self.merge_token(saved, acc.steam_id, acc.account_name, token):
                    counter["new"] += 1
            return counter["new"] > 0

        try:
            self._tokens.update(merge)
        except Exception as exc:  # noqa: BLE001 - a locked/unreadable vault is left untouched
            logger.warning(f"Token vault unavailable — nothing extracted ({type(exc).__name__}).")
            return 0
        return counter["new"]

    def _cached_token(self, connect_cache: dict, account_name: str) -> str:
        """The refresh token Steam remembers for ``account_name`` in local.vdf's
        ConnectCache, or "" when there is none / it isn't a JWT."""
        if not account_name:
            return ""
        encrypted = connect_cache.get(self._crypto.crc32_key(account_name), "")
        if not encrypted:
            # No cached refresh token for this account yet (e.g. never fully
            # logged in) — nothing to extract.
            return ""
        try:
            token = self._crypto.decrypt(encrypted, account_name)
        except Exception as exc:
            # DPAPI blob mismatched/corrupted for this one account — skip it
            # rather than aborting extraction for everyone else.
            logger.warning(f"Token decrypt failed for {account_name}: {type(exc).__name__}")
            return ""
        # ConnectCache can hold non-JWT junk; only keep refresh-token JWTs.
        return token if self._jwt.looks_like_jwt(token) else ""

    def merge_token(self, saved: dict, steam_id: str, account_name: str, token: str) -> bool:
        """Put ``token`` into the vault dict ``saved`` unless it holds the same
        or a newer one for ``steam_id``. True when ``saved`` changed."""
        existing = saved.get(steam_id)
        if existing is not None:
            # Already have a token. A re-login rotates the refresh token, so
            # ConnectCache may now hold a NEWER one — refresh ours to match.
            # Compare `iat` (not just inequality) so a manually-imported fresh
            # token can't be downgraded to an older cached one. Without this,
            # a stale stored token is never replaced and eventually stops
            # working (login/scrape both fail with AccessDenied).
            if existing.get("token") == token:
                return False
            if self._jwt.issued_at(token) <= self._jwt.issued_at(existing.get("token", "")):
                return False
            logger.info(f"Refreshed token: {account_name}")
        else:
            logger.info(f"Extracted token: {account_name}")
        saved[steam_id] = {"username": account_name, "token": token, "ts": time.time()}
        return True

    def connect_cache(self) -> dict:
        """local.vdf's ConnectCache (crc32 key → encrypted refresh token); {}
        when Steam has none or local.vdf can't be read."""
        local_vdf = self._process.local_vdf_path()
        if not os.path.exists(local_vdf):
            return {}
        try:
            vdf_data = self._files.read_vdf(local_vdf)
        except Exception as exc:
            logger.warning(f"local.vdf read error: {exc}")
            return {}
        cache = (
            vdf_data.get("MachineUserConfigStore", {})
            .get("Software", {})
            .get("Valve", {})
            .get("Steam", {})
            .get("ConnectCache", {})
        )
        return cache if isinstance(cache, dict) else {}

    def cached_session_token(self, account_name: str, connect_cache: dict | None = None) -> str:
        """The session (refresh token) Steam on this PC remembers for an
        account, "" when none. Read-only — nothing is written anywhere."""
        cache = self.connect_cache() if connect_cache is None else connect_cache
        return self._cached_token(cache, account_name)

    def account_names_by_steam_id(self) -> dict[str, str]:
        """SteamID64 → login name, from config.vdf's Accounts table (every
        account that ever signed in here) and loginusers.vdf."""
        return {
            str(int(id32) + STEAMID64_BASE): name
            for id32, name in self.account_names_by_id32().items()
            if id32.lstrip("-").isdigit()
        }

    def restore_login_entry(self, steam_id: str, username: str) -> bool:
        """Put an account back into loginusers.vdf WITHOUT making it the next
        login (MostRecent stays on whoever had it). Existing entries are never
        touched. True when the entry was added. Steam must be closed — it
        rewrites loginusers.vdf on exit."""
        steam_dir = self._process.install_path()
        if not steam_dir:
            return False
        path = os.path.join(steam_dir, "config", "loginusers.vdf")
        text = self._files.read_text(path) if os.path.exists(path) else ""
        if f'"{steam_id}"' in text:
            return False
        stamp = str(int(time.time()))
        new_text = self._vdf.append_loginuser_block(text, steam_id, username, stamp, most_recent=False)
        self._files.write_text(path, new_text)
        logger.info(f"Restored login entry: {username}")
        return True

    def perform_token_login(self, raw_token: str, disable_remote_play: bool = False) -> bool:
        try:
            logger.info("=== Token Login Start ===")
            steam_dir = self._process.install_path()
            if not steam_dir:
                logger.error("Steam path not found.")
                return False

            steam_config = os.path.join(steam_dir, "config")
            token = self._parser.sanitize_token(raw_token)
            username: str | None = None
            jwt_token = token

            if "----" in token:
                username, jwt_token = (
                    self._parser.sanitize_token(p) for p in token.split("----", 1)
                )
            elif ":" in token:
                username, jwt_token = (
                    self._parser.sanitize_token(p) for p in token.split(":", 1)
                )

            if not self._jwt.is_valid_format(jwt_token):
                logger.error("Invalid JWT.")
                return False

            steam_id = self._jwt.decode_steam_id(jwt_token)
            if not steam_id:
                logger.error("Could not decode SteamID from token.")
                return False
            if not username:
                username = steam_id

            logger.info(f"Account: {username} ({steam_id})")

            encrypted = self._crypto.encrypt(jwt_token, username)
            crc32_key = self._crypto.crc32_key(username)
            logger.info("Token encrypted.")

            config_path = os.path.join(steam_config, "config.vdf")
            if not os.path.exists(config_path):
                logger.error(f"config.vdf not found: {config_path}")
                return False

            vdf_data = self._files.read_vdf(config_path)
            (
                vdf_data.setdefault("InstallConfigStore", {})
                .setdefault("Software", {})
                .setdefault("Valve", {})
                .setdefault("Steam", {})
                .setdefault("Accounts", {})
            )[username] = {"SteamID": steam_id}
            self._files.write_vdf(config_path, vdf_data)
            logger.info("config.vdf updated.")

            loginusers_path = os.path.join(steam_config, "loginusers.vdf")
            if os.path.exists(loginusers_path):
                text = self._files.read_text(loginusers_path)
                if text.strip() and '"users"' in text:
                    new_text = self._vdf.patch_loginusers_text(text, steam_id, username)
                    if new_text != text:
                        self._files.write_text(loginusers_path, new_text)
                else:
                    vdf_data = self._files.read_vdf(loginusers_path)
                    self._vdf.merge_loginuser_entry(
                        vdf_data.setdefault("users", {}), steam_id, username
                    )
                    self._files.write_vdf(loginusers_path, vdf_data)
                logger.info("loginusers.vdf updated.")

            self._persona.set_state(steam_dir, steam_id, state=7)
            if disable_remote_play:
                self._persona.set_remote_play(steam_dir, steam_id, False)

            local_vdf = self._process.local_vdf_path()
            if os.path.exists(local_vdf):
                text = self._files.read_text(local_vdf)
                if text.strip() and '"ConnectCache"' in text:
                    new_text = self._vdf.patch_connect_cache(text, crc32_key, encrypted)
                    if new_text != text:
                        self._files.write_text(local_vdf, new_text)
                else:
                    vdf_data = self._files.read_vdf(local_vdf)
                    (
                        vdf_data.setdefault("MachineUserConfigStore", {})
                        .setdefault("Software", {})
                        .setdefault("Valve", {})
                        .setdefault("Steam", {})
                        .setdefault("ConnectCache", {})
                    )[crc32_key] = encrypted
                    self._files.write_vdf(local_vdf, vdf_data)
                logger.info("local.vdf (ConnectCache) updated.")
            else:
                logger.warning(f"local.vdf not found: {local_vdf}")

            self._tokens.store(steam_id, username, jwt_token)
            self._registry.set_autologin_with_remember(username)
            self._vdf.disable_user_chooser(steam_dir, self._files)
            logger.info("Token login pipeline complete.")
            return True
        except Exception as exc:
            logger.exception(f"Login error: {exc}")
            return False

    def switch_account(
        self, acc: dict, persona_state: int = 7, disable_remote_play: bool = False
    ) -> bool:
        steam_dir = self._process.install_path()
        if not steam_dir:
            logger.error("Steam path not found.")
            return False

        loginusers_path = os.path.join(steam_dir, "config", "loginusers.vdf")
        if not os.path.exists(loginusers_path):
            logger.error("loginusers.vdf not found.")
            return False

        try:
            text = self._files.read_text(loginusers_path)
            offline_val = "1" if persona_state == 0 else "0"
            text = self._vdf.patch_user_fields(
                text,
                acc["steamid"],
                {
                    "AllowAutoLogin": "1",
                    "RememberPassword": "1",
                    "WantsOfflineMode": offline_val,
                    "SkipOfflineModeWarning": offline_val,
                },
            )
            text = self._vdf.set_most_recent(text, acc["steamid"])
            self._files.write_text(loginusers_path, text)

            self._registry.set_autologin_with_remember(acc["account_name"])
            self._persona.set_state(steam_dir, acc["steamid"], persona_state)
            if disable_remote_play:
                self._persona.set_remote_play(steam_dir, acc["steamid"], False)
            self._vdf.disable_user_chooser(steam_dir, self._files)
            logger.info(f'Switched → {acc["account_name"]} (ePersonaState={persona_state})')
            return True
        except Exception as exc:
            logger.exception(f"Switch error: {exc}")
            return False

    def prepare_new_sign_in(self) -> str:
        """Close Steam and make its next start show the sign-in screen instead
        of signing into the last account: AutoLoginUser is cleared and no
        account stays marked MostRecent. Every remembered account and session
        stays as it is. Returns the previous AutoLoginUser so it can be put
        back if no one signs in."""
        self._process.kill()
        previous = self._registry.autologin_user()
        self._registry.set_autologin_user("")
        steam_dir = self._process.install_path()
        if steam_dir:
            path = os.path.join(steam_dir, "config", "loginusers.vdf")
            if os.path.exists(path):
                text = self._files.read_text(path)
                cleared = self._vdf.clear_most_recent(text)
                if cleared != text:
                    self._files.write_text(path, cleared)
        logger.info("Steam prepared for a new sign-in.")
        return previous

    def restore_autologin(self, account_name: str) -> None:
        """Put the auto-login account back after a sign-in that didn't happen."""
        if account_name and not self._registry.autologin_user():
            self._registry.set_autologin_user(account_name)

    def delete_loginuser(self, steam_id: str) -> bool:
        steam_dir = self._process.install_path()
        if not steam_dir:
            return False
        loginusers_path = os.path.join(steam_dir, "config", "loginusers.vdf")
        if not os.path.exists(loginusers_path):
            return False
        try:
            vdf_data = self._files.read_vdf(loginusers_path)
            users = vdf_data.get("users", {})
            if steam_id not in users:
                return False
            del users[steam_id]
            self._files.write_vdf(loginusers_path, vdf_data)
            logger.info(f"Deleted account {steam_id}.")
            return True
        except Exception as exc:
            logger.error(f"Delete error: {exc}")
            return False

    def set_cs2_launch_options(self, steam_dir: str, steam_id: str, options: str) -> None:
        self._persona.set_cs2_launch_options(steam_dir, steam_id, options)

    def copy_cs2_launch_options(self, steam_dir: str, src_sid: str, dst_sid: str) -> bool:
        return self._persona.copy_launch_options(steam_dir, src_sid, dst_sid)
