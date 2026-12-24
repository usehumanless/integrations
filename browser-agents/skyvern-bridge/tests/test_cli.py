"""CLI: --help/--version must work with no keys set (0.1.0 exited 1 on --help)."""

import os
import subprocess
import sys

import pytest

from humanless_skyvern_bridge import __version__
from humanless_skyvern_bridge.__main__ import main

KEYLESS_ENV = {k: v for k, v in os.environ.items() if k not in ("HUMANLESS_API_KEY", "SKYVERN_API_KEY", "BRIDGE_ALLOW_UNSIGNED")}


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_exits_0_without_keys(flag, capsys, monkeypatch):
    for k in ("HUMANLESS_API_KEY", "SKYVERN_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(SystemExit) as e:
        main([flag])
    assert e.value.code == 0
    out = capsys.readouterr().out
    assert "HUMANLESS_API_KEY" in out and "SKYVERN_API_KEY" in out


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version_exits_0_without_keys(flag, capsys, monkeypatch):
    monkeypatch.delenv("HUMANLESS_API_KEY", raising=False)
    with pytest.raises(SystemExit) as e:
        main([flag])
    assert e.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_no_key_still_fails_with_message(monkeypatch):
    monkeypatch.delenv("HUMANLESS_API_KEY", raising=False)
    with pytest.raises(SystemExit) as e:
        main([])
    assert "HUMANLESS_API_KEY" in str(e.value.code)


def test_unknown_flag_exits_2():
    with pytest.raises(SystemExit) as e:
        main(["--nope"])
    assert e.value.code == 2


def test_module_entrypoint_help_subprocess():
    r = subprocess.run([sys.executable, "-m", "humanless_skyvern_bridge", "--help"], env=KEYLESS_ENV, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "usage: humanless-skyvern-bridge" in r.stdout
