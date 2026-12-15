"""Platform data-path resolution (app/util/paths.py is the single source)."""
from __future__ import annotations

import os

import pytest

from app.util import paths


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv(paths.RESULTS_ENV_VAR, raising=False)


def test_dev_results_dir_is_repo_results():
    assert paths.is_frozen() is False
    assert paths.results_dir() == paths.REPO_ROOT / "results"
    assert paths.results_dir(None) == paths.REPO_ROOT / "results"


def test_explicit_argument_wins(tmp_path):
    assert paths.results_dir(tmp_path / "custom") == tmp_path / "custom"


def test_env_override(monkeypatch, tmp_path):
    monkeypatch.setenv(paths.RESULTS_ENV_VAR, str(tmp_path / "env-data"))
    assert paths.results_dir() == tmp_path / "env-data"
    assert paths.results_dir(tmp_path / "explicit") == tmp_path / "explicit"


def test_frozen_windows_layout(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    monkeypatch.setattr(paths, "_is_windows", lambda: True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalAppData"))
    root = tmp_path / "LocalAppData" / paths.APP_ID
    assert paths.results_dir() == root / "Data"
    assert paths.log_dir() == root / "Logs"
    assert paths.config_dir() == root / "Config"
    assert paths.cache_dir() == root / "Cache"


def test_frozen_linux_xdg_layout(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    monkeypatch.setattr(paths, "_is_windows", lambda: False)
    data, state = tmp_path / "data", tmp_path / "state"
    config, cache = tmp_path / "config", tmp_path / "cache"
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    monkeypatch.setenv("XDG_STATE_HOME", str(state))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache))
    assert paths.results_dir() == data / paths.APP_ID
    assert paths.log_dir() == state / paths.APP_ID
    assert paths.config_dir() == config / paths.APP_ID
    assert paths.cache_dir() == cache / paths.APP_ID


def test_ensure_dir_creates_and_is_idempotent(tmp_path):
    target = tmp_path / "a" / "b"
    paths.ensure_dir(target)
    assert target.is_dir()
    paths.ensure_dir(target)
    assert target.is_dir()


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="permission enforcement requires a non-root user")
def test_ensure_dir_permission_error_is_actionable(tmp_path):
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    os.chmod(blocked, 0o555)
    try:
        with pytest.raises(PermissionError, match="No permission"):
            paths.ensure_dir(blocked / "sub")
    finally:
        os.chmod(blocked, 0o755)