# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 bet3rd

from muezza.infrastructure.persistence import (
    AccountMetadataRepository,
    HwidProfileRepository,
    SettingsRepository,
    TokenRepository,
)
from muezza.domain.accounts.services.token_parser import TokenParser
from muezza.domain.auth.jwt_service import SteamJwtService
from muezza.domain.steam.services.login_service import SteamLoginService
from muezza.infrastructure.external.update_gateway import UpdateGateway
from muezza.infrastructure.steam.api_key_gateway import SteamApiKeyGateway
from muezza.infrastructure.steam.bans_gateway import SteamBansGateway
from muezza.infrastructure.steam.cs2_cloud_gateway import Cs2CloudGateway
from muezza.infrastructure.steam.cs2_config_gateway import Cs2ConfigGateway
from muezza.infrastructure.steam.crypto_gateway import SteamCryptoGateway
from muezza.infrastructure.steam.level_gateway import SteamLevelGateway
from muezza.infrastructure.steam.persona_gateway import PersonaGateway
from muezza.infrastructure.steam.process_gateway import SteamProcessGateway
from muezza.infrastructure.steam.profile_gateway import SteamProfileGateway
from muezza.infrastructure.steam.registry_gateway import SteamRegistryGateway
from muezza.infrastructure.steam.summaries_gateway import SteamSummariesGateway
from muezza.infrastructure.steam.userdata_gateway import UserdataGateway
from muezza.infrastructure.steam.vdf_file_gateway import VdfFileGateway


class AccountManagerFacade:
    """Composition root for account-manager application services."""

    def __init__(self, vault_key: bytes | None = None) -> None:
        self.settings = SettingsRepository()
        self.metadata = AccountMetadataRepository()
        self.tokens = TokenRepository(key=vault_key)
        self.hwid_profiles = HwidProfileRepository()
        self.parser = TokenParser()
        self.jwt = SteamJwtService()
        self.profiles = SteamProfileGateway()
        self.summaries = SteamSummariesGateway()
        self.bans = SteamBansGateway()
        self.levels = SteamLevelGateway()
        self.api_key = SteamApiKeyGateway()
        self.cs2_config = Cs2ConfigGateway()
        self.cs2_cloud = Cs2CloudGateway()
        self.userdata = UserdataGateway()
        self.steam_login = SteamLoginService(
            process=SteamProcessGateway(),
            files=VdfFileGateway(),
            crypto=SteamCryptoGateway(),
            registry=SteamRegistryGateway(),
            persona=PersonaGateway(),
            tokens=self.tokens,
            jwt=self.jwt,
            parser=self.parser,
        )
        self.updates = UpdateGateway()
