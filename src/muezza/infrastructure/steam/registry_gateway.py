# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd

_STEAM_KEY = r"Software\Valve\Steam"


class SteamRegistryGateway:
    def set_autologin_with_remember(self, account_name: str) -> None:
        import winreg

        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, _STEAM_KEY)
        winreg.SetValueEx(key, "AutoLoginUser", 0, winreg.REG_SZ, account_name)
        winreg.SetValueEx(key, "RememberPassword", 0, winreg.REG_DWORD, 1)
        winreg.CloseKey(key)

    def autologin_user(self) -> str:
        """The account Steam signs into on its next start ("" when none)."""
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _STEAM_KEY) as key:
                value, _ = winreg.QueryValueEx(key, "AutoLoginUser")
                return str(value or "")
        except OSError:
            return ""

    def set_autologin_user(self, account_name: str) -> None:
        """Set (or, with "", clear) the next auto-login account only."""
        import winreg

        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, _STEAM_KEY)
        winreg.SetValueEx(key, "AutoLoginUser", 0, winreg.REG_SZ, account_name)
        winreg.CloseKey(key)
