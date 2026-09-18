"""Tests for multi-account Pluggy credential-set resolution in Settings.

These exercise `Settings.pluggy_credential_sets()` /
`get_pluggy_credential_set()` — the parsing of the primary
PLUGGY_CLIENT_ID/SECRET/LABEL plus indexed PLUGGY_CLIENT_ID_<n> sets from the
process environment (issue: multiple Pluggy accounts).
"""

import pytest

from app.core.config import PLUGGY_DEFAULT_SET_KEY, Settings


def _settings_with_env(monkeypatch, env: dict[str, str]) -> Settings:
    """Build a Settings reading ONLY the provided Pluggy env, ignoring .env.

    All PLUGGY_* vars are cleared first so a developer's real .env can't leak
    into the assertions, then the test's values are set and a fresh Settings
    is constructed with env_file disabled.
    """
    for name in list(__import__("os").environ):
        if name.startswith("PLUGGY_"):
            monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return Settings(_env_file=None)


def test_single_default_set(monkeypatch):
    settings = _settings_with_env(
        monkeypatch,
        {"PLUGGY_CLIENT_ID": "cid", "PLUGGY_CLIENT_SECRET": "csecret"},
    )
    sets = settings.pluggy_credential_sets()
    assert list(sets.keys()) == [PLUGGY_DEFAULT_SET_KEY]
    default = sets[PLUGGY_DEFAULT_SET_KEY]
    assert default.client_id == "cid"
    assert default.client_secret.get_secret_value() == "csecret"
    # Label falls back to the key when PLUGGY_LABEL is unset.
    assert default.label == PLUGGY_DEFAULT_SET_KEY


def test_no_pluggy_configured_returns_empty(monkeypatch):
    settings = _settings_with_env(monkeypatch, {})
    assert settings.pluggy_credential_sets() == {}
    with pytest.raises(ValueError):
        settings.get_pluggy_credential_set()


def test_two_sets_with_labels(monkeypatch):
    settings = _settings_with_env(
        monkeypatch,
        {
            "PLUGGY_CLIENT_ID": "cid1",
            "PLUGGY_CLIENT_SECRET": "sec1",
            "PLUGGY_LABEL": "Tassio",
            "PLUGGY_CLIENT_ID_2": "cid2",
            "PLUGGY_CLIENT_SECRET_2": "sec2",
            "PLUGGY_LABEL_2": "Spouse",
        },
    )
    sets = settings.pluggy_credential_sets()
    # Default first, then numeric ascending.
    assert list(sets.keys()) == [PLUGGY_DEFAULT_SET_KEY, "2"]
    assert sets[PLUGGY_DEFAULT_SET_KEY].label == "Tassio"
    assert sets["2"].client_id == "cid2"
    assert sets["2"].client_secret.get_secret_value() == "sec2"
    assert sets["2"].label == "Spouse"


def test_indexed_set_without_label_defaults_to_suffix(monkeypatch):
    settings = _settings_with_env(
        monkeypatch,
        {
            "PLUGGY_CLIENT_ID": "cid1",
            "PLUGGY_CLIENT_SECRET": "sec1",
            "PLUGGY_CLIENT_ID_3": "cid3",
            "PLUGGY_CLIENT_SECRET_3": "sec3",
        },
    )
    sets = settings.pluggy_credential_sets()
    assert set(sets.keys()) == {PLUGGY_DEFAULT_SET_KEY, "3"}
    assert sets["3"].label == "3"


def test_multiple_indexed_sets_sorted_numerically(monkeypatch):
    settings = _settings_with_env(
        monkeypatch,
        {
            "PLUGGY_CLIENT_ID": "cid1",
            "PLUGGY_CLIENT_SECRET": "sec1",
            "PLUGGY_CLIENT_ID_10": "cid10",
            "PLUGGY_CLIENT_SECRET_10": "sec10",
            "PLUGGY_CLIENT_ID_2": "cid2",
            "PLUGGY_CLIENT_SECRET_2": "sec2",
        },
    )
    sets = settings.pluggy_credential_sets()
    # "2" before "10" — sorted numerically, not lexically.
    assert list(sets.keys()) == [PLUGGY_DEFAULT_SET_KEY, "2", "10"]


def test_indexed_set_missing_client_id_is_ignored(monkeypatch):
    # A secret without a matching client id declares nothing.
    settings = _settings_with_env(
        monkeypatch,
        {
            "PLUGGY_CLIENT_ID": "cid1",
            "PLUGGY_CLIENT_SECRET": "sec1",
            "PLUGGY_CLIENT_SECRET_2": "sec2",
        },
    )
    assert list(settings.pluggy_credential_sets().keys()) == [PLUGGY_DEFAULT_SET_KEY]


def test_get_set_falls_back_to_default_for_unknown_key(monkeypatch):
    settings = _settings_with_env(
        monkeypatch,
        {"PLUGGY_CLIENT_ID": "cid1", "PLUGGY_CLIENT_SECRET": "sec1"},
    )
    resolved = settings.get_pluggy_credential_set("nonexistent")
    assert resolved.key == PLUGGY_DEFAULT_SET_KEY
    assert resolved.client_id == "cid1"


def test_get_set_none_key_returns_default(monkeypatch):
    settings = _settings_with_env(
        monkeypatch,
        {
            "PLUGGY_CLIENT_ID": "cid1",
            "PLUGGY_CLIENT_SECRET": "sec1",
            "PLUGGY_CLIENT_ID_2": "cid2",
            "PLUGGY_CLIENT_SECRET_2": "sec2",
        },
    )
    assert settings.get_pluggy_credential_set(None).key == PLUGGY_DEFAULT_SET_KEY


def test_get_set_resolves_indexed_key(monkeypatch):
    settings = _settings_with_env(
        monkeypatch,
        {
            "PLUGGY_CLIENT_ID": "cid1",
            "PLUGGY_CLIENT_SECRET": "sec1",
            "PLUGGY_CLIENT_ID_2": "cid2",
            "PLUGGY_CLIENT_SECRET_2": "sec2",
        },
    )
    resolved = settings.get_pluggy_credential_set("2")
    assert resolved.key == "2"
    assert resolved.client_id == "cid2"


def test_only_indexed_set_no_default_falls_back_to_first(monkeypatch):
    # Unusual, but if only an indexed set exists, resolution must not crash.
    settings = _settings_with_env(
        monkeypatch,
        {"PLUGGY_CLIENT_ID_2": "cid2", "PLUGGY_CLIENT_SECRET_2": "sec2"},
    )
    resolved = settings.get_pluggy_credential_set(None)
    assert resolved.key == "2"
