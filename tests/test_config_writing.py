# Copyright 2020-2026 Jim Bosch
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice,
#    this list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
# ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE
# LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
# CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
# SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
# INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
# CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
# ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
# POSSIBILITY OF SUCH DAMAGE.

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import textwrap

import pytest

from tkt.pyright import Pyright
from tkt.utils import read_json_file, write_json_file
from tkt.zed import Zed

_PACKAGE = "meas_algorithms"
_ZED_BASE = {"tab_size": 4, "preferred_line_length": 110}
_ZED_PACKAGE = {"format_on_save": "on"}
_PYRIGHT_BASE = {"include": ["."], "reportMissingImports": "warning"}
_PYRIGHT_PACKAGE = {"strict": ["src"]}
_HUMAN_SETTINGS = '{"tab_size": 2}\n'


def _workspace(tmp_path):
    """Create the workspace's one package directory; return its path."""
    package = tmp_path / _PACKAGE
    (package / ".zed").mkdir(parents=True)
    return package


def _write_zed(tmp_path):
    Zed(dict(_ZED_BASE), {_PACKAGE: dict(_ZED_PACKAGE)}).write(
        "DM-1", str(tmp_path), (_PACKAGE,), workspace=None, environment=None
    )


def _write_pyright(tmp_path):
    Pyright(dict(_PYRIGHT_BASE), {_PACKAGE: dict(_PYRIGHT_PACKAGE)}).write(
        "DM-1", str(tmp_path), (_PACKAGE,), workspace=None, environment=None
    )


# A non-serializable value that kills the process the moment the JSON encoder
# reaches it, leaving an unflushed output buffer behind -- what SIGKILL or an
# OOM kill does to a writer that truncates its destination before serializing.
_HARD_KILL_SCRIPT = textwrap.dedent(
    """
    import os
    import sys

    sys.path.insert(0, sys.argv[1])
    from tkt.utils import write_json_file


    class KilledMidway(dict):
        def items(self):
            os._exit(137)


    write_json_file(
        {"tab_size": 4, "preferences": KilledMidway([("git", {"inline_blame": True})])},
        sys.argv[2],
    )
    """
)


def test_read_json_file_rejects_empty_by_default(tmp_path):
    """An empty file is a corrupt config tkt cannot regenerate: fail loudly."""
    path = tmp_path / "pyrightconfig.json"
    path.write_text("")
    with pytest.raises(ValueError):
        read_json_file(str(path))


def test_read_json_file_allow_empty_returns_empty_dict(tmp_path):
    """``allow_empty`` turns an empty (or blank) file into no data at all."""
    blank = tmp_path / "settings.json"
    blank.write_text("")
    assert read_json_file(str(blank), allow_empty=True) == {}
    whitespace = tmp_path / "whitespace.json"
    whitespace.write_text("\n   \t\n")
    assert read_json_file(str(whitespace), allow_empty=True) == {}


def test_read_json_file_allow_empty_merges_nothing(tmp_path):
    """An empty file leaves the tkt defaults it is merged into untouched."""
    path = tmp_path / "settings.json"
    path.write_text("")
    target = {"tab_size": 4}
    assert read_json_file(str(path), target=target, allow_empty=True) == {"tab_size": 4}


def test_read_json_file_warns_when_ignoring_empty(tmp_path, caplog):
    """Silently discarding a human's config file needs a warning naming it."""
    path = tmp_path / "settings.json"
    path.write_text("")
    with caplog.at_level(logging.WARNING):
        read_json_file(str(path), target={"tab_size": 4}, allow_empty=True)
    assert any("empty" in r.getMessage().lower() and str(path) in r.getMessage() for r in caplog.records)


def test_zed_write_ignores_empty_workspace_settings(tmp_path):
    """A 0-byte workspace .zed/settings.json is rewritten from tkt defaults."""
    _workspace(tmp_path)
    settings = tmp_path / ".zed" / "settings.json"
    settings.parent.mkdir(exist_ok=True)
    settings.write_bytes(b"")
    _write_zed(tmp_path)
    assert json.loads(settings.read_text()) == _ZED_BASE


def test_zed_write_ignores_whitespace_only_workspace_settings(tmp_path):
    """Blank space in the workspace .zed/settings.json counts as empty."""
    _workspace(tmp_path)
    settings = tmp_path / ".zed" / "settings.json"
    settings.parent.mkdir(exist_ok=True)
    settings.write_bytes(b"\n   \t\n")
    _write_zed(tmp_path)
    assert json.loads(settings.read_text()) == _ZED_BASE


def test_zed_write_ignores_empty_package_settings(tmp_path):
    """A 0-byte package .zed/settings.json is regenerated from tkt defaults."""
    package = _workspace(tmp_path)
    (package / ".zed" / "settings.json").write_bytes(b"")
    _write_zed(tmp_path)
    assert json.loads((package / ".zed" / "settings.json").read_text()) == _ZED_PACKAGE


def test_zed_write_keeps_human_workspace_settings(tmp_path):
    """A readable workspace .zed/settings.json still overrides tkt defaults."""
    _workspace(tmp_path)
    settings = tmp_path / ".zed" / "settings.json"
    settings.parent.mkdir(exist_ok=True)
    settings.write_text(_HUMAN_SETTINGS)
    _write_zed(tmp_path)
    assert json.loads(settings.read_text()) == {"tab_size": 2, "preferred_line_length": 110}


def test_pyright_write_ignores_empty_workspace_config(tmp_path):
    """A 0-byte workspace pyrightconfig.json is rewritten from tkt defaults."""
    _workspace(tmp_path)
    config = tmp_path / "pyrightconfig.json"
    config.write_bytes(b"")
    _write_pyright(tmp_path)
    assert json.loads(config.read_text()) == _PYRIGHT_BASE


def test_pyright_write_ignores_empty_package_config(tmp_path):
    """A 0-byte package pyrightconfig.json is regenerated from defaults."""
    package = _workspace(tmp_path)
    (package / "pyrightconfig.json").write_bytes(b"")
    _write_pyright(tmp_path)
    assert json.loads((package / "pyrightconfig.json").read_text()) == _PYRIGHT_PACKAGE


def test_write_json_file_keeps_original_when_serialization_fails(tmp_path):
    """A value json cannot encode must leave the existing file alone."""
    path = tmp_path / "settings.json"
    path.write_text(_HUMAN_SETTINGS)
    with pytest.raises(TypeError):
        write_json_file({"tab_size": 4, "bad": object()}, str(path))
    assert path.read_text() == _HUMAN_SETTINGS


def test_write_json_file_survives_hard_kill(tmp_path):
    """A writer killed mid-serialization leaves the existing file alone."""
    path = tmp_path / "settings.json"
    path.write_text(_HUMAN_SETTINGS)
    tkt_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    result = subprocess.run(
        [sys.executable, "-c", _HARD_KILL_SCRIPT, tkt_root, str(path)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert (result.returncode, result.stderr) == (137, ""), "writer did not die mid-serialization"
    assert json.loads(path.read_text()) == {"tab_size": 2}


def test_write_json_file_leaves_no_temporary_file(tmp_path):
    """A successful write leaves only the destination behind."""
    path = tmp_path / "settings.json"
    write_json_file({"tab_size": 4}, str(path))
    assert [p.name for p in tmp_path.iterdir()] == ["settings.json"]
