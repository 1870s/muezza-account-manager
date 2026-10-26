# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd

import os
import threading
import time
from collections.abc import Callable
from typing import Any

from muezza.config.settings import ACCOUNT_MANAGER_DATA_DIR
from muezza.infrastructure.persistence import vault_crypto
from muezza.infrastructure.persistence.secure_store import SecureJsonStore


def default_token_path() -> str:
    return os.path.join(ACCOUNT_MANAGER_DATA_DIR, "tokens.json")


def vault_file_is_password_protected(path: str | None = None) -> bool:
    """Whether the token file on disk is an AES (master-password) vault —
    independent of what settings.json claims, so a crash between re-encrypting
    the vault and saving the settings can be detected and repaired."""
    try:
        with open(path or default_token_path(), "rb") as f:
            return vault_crypto.is_vault_blob(f.read(len(vault_crypto.MAGIC)))
    except OSError:
        return False

# One lock for every repository pointing at the vault: the UI thread (grid
# refresh → token extraction) and worker threads (switch, bulk import, account
# check) all read-modify-write the same file, and an unserialized pair loses
# whichever write lands first.
_VAULT_LOCK = threading.RLock()


class TokenRepository:
    def __init__(self, path: str | None = None, key: bytes | None = None) -> None:
        # Tokens are refresh-token JWTs: encrypted at rest (DPAPI, or AES when a
        # master-password key is supplied).
        self._path = path or default_token_path()
        self._store = SecureJsonStore(self._path, key=key)

    @property
    def path(self) -> str:
        return self._path

    def load_all(self) -> dict[str, dict[str, Any]]:
        return self._store.read()

    def load_all_strict(self) -> dict[str, dict[str, Any]]:
        """Like `load_all`, but raises `SecureStoreUnavailable` if the token file
        exists yet can't be decrypted (locked vault, bad blob). For callers that
        must not mistake "couldn't read tokens" for "no tokens"."""
        return self._store.read(strict=True)

    def save_all(self, tokens: dict[str, dict[str, Any]]) -> None:
        with _VAULT_LOCK:
            self._store.write(tokens)

    def update(self, mutate: Callable[[dict[str, dict[str, Any]]], bool]) -> bool:
        """Read-modify-write the vault atomically with respect to other threads.

        ``mutate`` edits the dict in place and returns True when it changed
        something (only then is the file rewritten). The read is strict: a vault
        that exists but can't be decrypted raises `SecureStoreUnavailable`
        rather than being replaced by a near-empty document — the way a single
        failed read used to wipe every saved token."""
        with _VAULT_LOCK:
            data = self._store.read(strict=True)
            changed = bool(mutate(data))
            if changed:
                self._store.write(data)
            return changed

    def rekey(self, new_key: bytes | None) -> None:
        """Re-encrypt the token file from the current key to `new_key`."""
        with _VAULT_LOCK:
            data = self._store.read(strict=True)
            self._store.set_key(new_key)
            self._store.write(data)

    def store(self, steam_id: str, username: str, token: str) -> None:
        def put(saved: dict) -> bool:
            saved[steam_id] = {"username": username, "token": token, "ts": time.time()}
            return True

        self.update(put)

    def remove(self, steam_id: str) -> bool:
        def drop(saved: dict) -> bool:
            return saved.pop(steam_id, None) is not None

        return self.update(drop)
