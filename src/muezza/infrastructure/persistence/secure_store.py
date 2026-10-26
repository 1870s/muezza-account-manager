# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd

"""Encrypted JSON store for sensitive data at rest (saved tokens).

Two modes:
  * DPAPI (default): bound to the current Windows user — a copied file is useless
    elsewhere, but local same-user code can still decrypt it.
  * Master password: AES-256-GCM with a PBKDF2-derived key (see `vault_crypto`).
    Adds a secret only the user knows, on top of the at-rest protection.

The mode is decided by whether a `key` is provided. On read the on-disk format
is auto-detected, and a file in the "wrong" format is transparently re-saved in
the active mode — so enabling/disabling the password, or upgrading from a legacy
plaintext file, never strands data.

Every write first keeps the previous, still-readable file as ``<name>.bak``; a
main file that turns out corrupt (bad sectors, a tool that edited it, a crash
in an old non-atomic version) is then read from that backup instead of being
treated as "no tokens".
"""

import json
import logging
import os
from typing import Any

import win32crypt

from muezza.infrastructure.persistence.atomic_write import atomic_write_bytes
from muezza.infrastructure.persistence import vault_crypto

logger = logging.getLogger(__name__)

# Fixed app-level entropy; ties the DPAPI blob to this app + the Windows user.
# Kept from WareStore on purpose: changing it would make every existing vault
# (including ones copied over from WareStore) impossible to decrypt.
_ENTROPY = b"warestore-vault-v1"
_CRYPTPROTECT_UI_FORBIDDEN = 0x01


class SecureStoreUnavailable(Exception):
    """The store exists but could not be decrypted/read (locked vault, bad blob,
    unreadable file). Distinct from a genuinely empty/absent store — callers that
    must fail closed (e.g. irreversible deletes) treat this as "unknown", not
    "no data"."""


class _Locked(Exception):
    """A password-protected blob read without its key."""


def _protect(raw: bytes) -> bytes:
    blob = win32crypt.CryptProtectData(
        raw, "warestore vault", _ENTROPY, None, None, _CRYPTPROTECT_UI_FORBIDDEN
    )
    return blob[0] if isinstance(blob, (tuple, list)) else blob


def _unprotect(blob: bytes) -> bytes:
    _desc, plaintext = win32crypt.CryptUnprotectData(blob, _ENTROPY, None, None, 0)
    return plaintext


class SecureJsonStore:
    """A JSON document encrypted at rest (DPAPI, or AES when a key is set)."""

    def __init__(self, path: str, key: bytes | None = None) -> None:
        self._path = path
        self._key = key

    def set_key(self, key: bytes | None) -> None:
        self._key = key

    def read(
        self, default: dict[str, Any] | None = None, *, strict: bool = False
    ) -> dict[str, Any]:
        """Decrypt and return the stored document.

        A missing/empty file returns the default (genuinely no data). When
        `strict` is set, a store that exists but cannot be read/decrypted raises
        `SecureStoreUnavailable` instead of silently falling back to the default,
        so safety-critical callers can tell "no data" apart from "unavailable".
        """

        def _unavailable(reason: str) -> dict[str, Any]:
            if strict:
                raise SecureStoreUnavailable(f"{os.path.basename(self._path)}: {reason}")
            return dict(default or {})

        name = os.path.basename(self._path)
        try:
            with open(self._path, "rb") as f:
                blob = f.read()
        except FileNotFoundError:
            return dict(default or {})
        except OSError as exc:
            logger.warning(f"Could not read {self._path}: {exc}")
            return _unavailable(str(exc))

        if not blob.strip():
            backup = self._read_backup()
            return backup if backup is not None else dict(default or {})

        try:
            data, resave = self._decode(blob)
        except _Locked:
            logger.error(f"{name} is password-protected but locked.")
            return _unavailable("password-protected but locked")
        except Exception as exc:
            logger.error(f"Vault decrypt failed for {self._path}: {type(exc).__name__}")
            backup = self._read_backup()
            if backup is not None:
                logger.warning(f"{name} is unreadable — using its backup ({name}.bak).")
                return backup
            return _unavailable(f"decrypt failed: {type(exc).__name__}")
        if resave:
            logger.info(f"Re-saving {name} in the active vault format.")
            self.write(data)
        return data

    def _decode(self, blob: bytes) -> tuple[dict[str, Any], bool]:
        """(document, needs re-saving in the active format). Raises `_Locked`
        for a password blob without a key, anything else for a bad blob."""
        # AES vault (master password).
        if vault_crypto.is_vault_blob(blob):
            if self._key is None:
                raise _Locked()
            return _as_document(json.loads(vault_crypto.decrypt(self._key, blob).decode("utf-8"))), False
        # Legacy plaintext JSON → migrate into the active mode.
        try:
            return _as_document(json.loads(blob.decode("utf-8"))), True
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass
        # DPAPI blob; in password mode it's upgraded to AES on the next save.
        return _as_document(json.loads(_unprotect(blob).decode("utf-8"))), self._key is not None

    def _backup_path(self) -> str:
        return self._path + ".bak"

    def _read_backup(self) -> dict[str, Any] | None:
        try:
            with open(self._backup_path(), "rb") as f:
                blob = f.read()
            if not blob.strip():
                return None
            return self._decode(blob)[0]
        except Exception:  # noqa: BLE001 - no usable backup
            return None

    def _encode(self, data: dict[str, Any]) -> bytes:
        raw = json.dumps(data, indent=2).encode("utf-8")
        return vault_crypto.encrypt(self._key, raw) if self._key is not None else _protect(raw)

    def _backup_blob(self, previous: bytes) -> bytes | None:
        """What to keep as the backup of ``previous``: its data re-encrypted in
        the ACTIVE mode, so that turning on the master password (or migrating
        a legacy plaintext file) never leaves a weaker copy behind. A password
        blob this store can't open is kept as-is (only its owner can read it);
        an unreadable one isn't kept at all (the older backup stays)."""
        if not previous.strip():
            return None
        try:
            return self._encode(self._decode(previous)[0])
        except _Locked:
            return previous
        except Exception:  # noqa: BLE001
            return None

    def write(self, data: dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(self._path), exist_ok=True)
        blob = self._encode(data)
        try:
            with open(self._path, "rb") as f:
                previous = f.read()
        except OSError:
            previous = b""
        backup = self._backup_blob(previous)
        if backup is not None:
            atomic_write_bytes(self._backup_path(), backup)
        # Atomic swap: a half-written vault is unrecoverable -- every saved
        # refresh token would be lost.
        atomic_write_bytes(self._path, blob)


def _as_document(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("vault document is not an object")
    return value
