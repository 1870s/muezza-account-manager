import os

import vdf

from muezza.infrastructure.steam import steam_backup
from muezza.infrastructure.steam.persona_gateway import PersonaGateway
from muezza.infrastructure.steam.vdf_file_gateway import VdfFileGateway

SID = "76561198000000001"
ID32 = str(int(SID) - 76561197960265728)


def _copies(root):
    out = []
    for folder, _dirs, files in os.walk(root):
        out += [os.path.join(folder, f) for f in files if f != "source.txt"]
    return out


def test_first_write_of_a_session_copies_the_original(tmp_path):
    path = tmp_path / "loginusers.vdf"
    path.write_text('"users"\n{\n}\n', encoding="utf-8")
    files = VdfFileGateway()
    files.write_text(str(path), '"users"\n{\n\t"x"\n\t{\n\t}\n}\n')
    files.write_text(str(path), "second write")  # same session: no second copy
    copies = _copies(steam_backup.BACKUP_DIR)
    assert len(copies) == 1
    assert open(copies[0], encoding="utf-8").read() == '"users"\n{\n}\n'


def test_source_note_names_the_original_path(tmp_path):
    path = tmp_path / "config.vdf"
    path.write_text("x", encoding="utf-8")
    dest = steam_backup.backup_before_write(str(path))
    note = os.path.join(os.path.dirname(dest), "source.txt")
    assert open(note, encoding="utf-8").read().strip() == str(path)


def test_only_the_newest_copies_are_kept(tmp_path):
    path = tmp_path / "local.vdf"
    path.write_text("x", encoding="utf-8")
    for _ in range(4):
        steam_backup._reset_for_tests()  # a new session each time
        steam_backup.backup_before_write(str(path), keep=2)
    assert len(_copies(steam_backup.BACKUP_DIR)) == 2


def test_missing_file_is_not_an_error(tmp_path):
    assert steam_backup.backup_before_write(str(tmp_path / "nope.vdf")) is None


def test_corrupt_localconfig_is_never_rebuilt(tmp_path):
    cfg_dir = tmp_path / "userdata" / ID32 / "config"
    cfg_dir.mkdir(parents=True)
    localconfig = cfg_dir / "localconfig.vdf"
    damaged = '"UserLocalConfigStore"\n{\n\t"friends"\n\t{\n'  # unbalanced braces
    localconfig.write_text(damaged, encoding="utf-8")
    PersonaGateway().set_state(str(tmp_path), SID, state=7)
    assert localconfig.read_text(encoding="utf-8") == damaged  # every other setting survives


def test_persona_state_keeps_the_rest_of_localconfig(tmp_path):
    cfg_dir = tmp_path / "userdata" / ID32 / "config"
    cfg_dir.mkdir(parents=True)
    localconfig = cfg_dir / "localconfig.vdf"
    localconfig.write_text(
        vdf.dumps({"UserLocalConfigStore": {"streaming_v2": {"EnableStreaming": "1"}}}),
        encoding="utf-8",
    )
    PersonaGateway().set_state(str(tmp_path), SID, state=7)
    data = vdf.loads(localconfig.read_text(encoding="utf-8"))["UserLocalConfigStore"]
    assert data["streaming_v2"]["EnableStreaming"] == "1"
    assert data["friends"]["PersonaStateDesired"] == "7"
    assert len(_copies(steam_backup.BACKUP_DIR)) == 1  # the original was copied first
