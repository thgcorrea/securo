"""Tests for multi-account credential resolution in PluggyProvider.

Focus: `_ensure_api_key` authenticates against the credential set named by a
connection's stored `pluggy_account`, caches keys per set (no cross-account
leakage), and `handle_oauth_callback` stamps the chosen set onto the returned
credentials.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.core.config import PLUGGY_DEFAULT_SET_KEY, PluggyCredentialSet
from app.providers.pluggy import PLUGGY_ACCOUNT_CREDENTIAL_KEY, PluggyProvider
from pydantic import SecretStr


@pytest.fixture(autouse=True)
def _clear_key_cache():
    """Each test starts with an empty per-set API-key cache."""
    PluggyProvider._api_key_cache.clear()
    yield
    PluggyProvider._api_key_cache.clear()


def _two_sets() -> dict[str, PluggyCredentialSet]:
    return {
        PLUGGY_DEFAULT_SET_KEY: PluggyCredentialSet(
            key=PLUGGY_DEFAULT_SET_KEY,
            client_id="cid1",
            client_secret=SecretStr("sec1"),
            label="Primary",
        ),
        "2": PluggyCredentialSet(
            key="2",
            client_id="cid2",
            client_secret=SecretStr("sec2"),
            label="Spouse",
        ),
    }


def _auth_client(api_key: str) -> MagicMock:
    """Mock httpx client whose POST /auth returns the given apiKey."""
    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.json = MagicMock(return_value={"apiKey": api_key})
    client = MagicMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)
    return client


@pytest.mark.asyncio
async def test_ensure_api_key_uses_selected_set_credentials():
    sets = _two_sets()
    settings = MagicMock()
    settings.get_pluggy_credential_set = lambda key=None: sets.get(key or PLUGGY_DEFAULT_SET_KEY, sets[PLUGGY_DEFAULT_SET_KEY])
    client = _auth_client("key-for-2")

    provider = PluggyProvider()
    with patch("app.providers.pluggy.get_settings", return_value=settings), patch(
        "app.providers.pluggy.httpx.AsyncClient", return_value=client
    ):
        key = await provider._ensure_api_key("2")

    assert key == "key-for-2"
    # Authenticated with set 2's credentials, not the default's.
    posted = client.post.call_args.kwargs["json"]
    assert posted["clientId"] == "cid2"
    assert posted["clientSecret"] == "sec2"


@pytest.mark.asyncio
async def test_api_key_cache_is_per_set_no_cross_contamination():
    sets = _two_sets()
    settings = MagicMock()
    settings.get_pluggy_credential_set = lambda key=None: sets[key] if key in sets else sets[PLUGGY_DEFAULT_SET_KEY]

    provider = PluggyProvider()

    # First auth for default set.
    with patch("app.providers.pluggy.get_settings", return_value=settings), patch(
        "app.providers.pluggy.httpx.AsyncClient", return_value=_auth_client("key-default")
    ):
        assert await provider._ensure_api_key(PLUGGY_DEFAULT_SET_KEY) == "key-default"

    # Auth for set 2 must mint its OWN key, not reuse default's cache.
    with patch("app.providers.pluggy.get_settings", return_value=settings), patch(
        "app.providers.pluggy.httpx.AsyncClient", return_value=_auth_client("key-2")
    ):
        assert await provider._ensure_api_key("2") == "key-2"

    # A second call for the default set is served from cache (client would
    # raise if hit, since we don't provide a mock here).
    with patch("app.providers.pluggy.get_settings", return_value=settings):
        assert await provider._ensure_api_key(PLUGGY_DEFAULT_SET_KEY) == "key-default"
        assert await provider._ensure_api_key("2") == "key-2"


@pytest.mark.asyncio
async def test_unknown_key_resolves_and_caches_under_default():
    sets = {
        PLUGGY_DEFAULT_SET_KEY: PluggyCredentialSet(
            key=PLUGGY_DEFAULT_SET_KEY,
            client_id="cid1",
            client_secret=SecretStr("sec1"),
            label="Primary",
        ),
    }
    settings = MagicMock()
    # Mirror the real fallback: unknown key -> default set.
    settings.get_pluggy_credential_set = lambda key=None: sets[PLUGGY_DEFAULT_SET_KEY]

    provider = PluggyProvider()
    with patch("app.providers.pluggy.get_settings", return_value=settings), patch(
        "app.providers.pluggy.httpx.AsyncClient", return_value=_auth_client("key-default")
    ):
        key = await provider._ensure_api_key("bogus")

    assert key == "key-default"
    # Cached under both the resolved default key and the requested alias.
    assert PluggyProvider._api_key_cache[PLUGGY_DEFAULT_SET_KEY][0] == "key-default"
    assert PluggyProvider._api_key_cache["bogus"][0] == "key-default"


def _item_client() -> MagicMock:
    """Mock client for handle_oauth_callback: /items and /accounts GETs."""
    item_resp = MagicMock()
    item_resp.raise_for_status = MagicMock()
    item_resp.json = MagicMock(return_value={"connector": {"name": "Nubank"}})
    accounts_resp = MagicMock()
    accounts_resp.raise_for_status = MagicMock()
    accounts_resp.json = MagicMock(return_value={"results": []})
    client = MagicMock()
    client.get = AsyncMock(side_effect=[item_resp, accounts_resp])
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)
    return client


@pytest.mark.asyncio
async def test_callback_stamps_non_default_account_into_credentials():
    provider = PluggyProvider()
    with patch.object(
        PluggyProvider, "_headers", new=AsyncMock(return_value={"X-API-KEY": "k"})
    ), patch("app.providers.pluggy.httpx.AsyncClient", return_value=_item_client()):
        data = await provider.handle_oauth_callback("item-xyz", pluggy_account="2")

    assert data.credentials["item_id"] == "item-xyz"
    assert data.credentials[PLUGGY_ACCOUNT_CREDENTIAL_KEY] == "2"


@pytest.mark.asyncio
async def test_callback_default_account_keeps_legacy_credential_shape():
    provider = PluggyProvider()
    with patch.object(
        PluggyProvider, "_headers", new=AsyncMock(return_value={"X-API-KEY": "k"})
    ), patch("app.providers.pluggy.httpx.AsyncClient", return_value=_item_client()):
        data = await provider.handle_oauth_callback("item-abc", pluggy_account=PLUGGY_DEFAULT_SET_KEY)

    # No pluggy_account key for the default set, so existing connections and
    # new default-account connections share one credential shape.
    assert data.credentials == {"item_id": "item-abc"}


@pytest.mark.asyncio
async def test_headers_derive_account_from_stored_credentials():
    """get_accounts must authenticate with the set named by the connection."""
    captured: dict = {}

    async def fake_ensure(self, pluggy_account="default"):
        captured["account"] = pluggy_account
        return "k"

    accounts_resp = MagicMock()
    accounts_resp.raise_for_status = MagicMock()
    accounts_resp.json = MagicMock(return_value={"results": []})
    client = MagicMock()
    client.get = AsyncMock(return_value=accounts_resp)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)

    provider = PluggyProvider()
    with patch.object(PluggyProvider, "_ensure_api_key", new=fake_ensure), patch(
        "app.providers.pluggy.httpx.AsyncClient", return_value=client
    ):
        await provider.get_accounts({"item_id": "i", PLUGGY_ACCOUNT_CREDENTIAL_KEY: "2"})

    assert captured["account"] == "2"


def _connect_token_client() -> MagicMock:
    """Mock client whose POST /connect_token returns an accessToken and
    records the request body."""
    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.json = MagicMock(return_value={"accessToken": "widget-token"})
    client = MagicMock()
    client.post = AsyncMock(return_value=response)
    client.__aenter__ = AsyncMock(return_value=client)
    client.__aexit__ = AsyncMock(return_value=None)
    return client


@pytest.mark.asyncio
async def test_connect_token_namespaces_client_user_id_for_non_default_set():
    """A non-default set must namespace clientUserId so Pluggy Connect does not
    surface another set's already-connected items for the same Securo user."""
    provider = PluggyProvider()
    client = _connect_token_client()
    with patch.object(
        PluggyProvider, "_headers", new=AsyncMock(return_value={"X-API-KEY": "k"})
    ), patch("app.providers.pluggy.httpx.AsyncClient", return_value=client):
        await provider.create_connect_token("user-123", pluggy_account="2")

    body = client.post.call_args.kwargs["json"]
    assert body["clientUserId"] == "user-123:2"


@pytest.mark.asyncio
async def test_connect_token_default_set_keeps_bare_client_user_id():
    """The default set keeps the bare user id so pre-existing items and their
    update/reconnect tokens still resolve to the same namespace."""
    provider = PluggyProvider()
    client = _connect_token_client()
    with patch.object(
        PluggyProvider, "_headers", new=AsyncMock(return_value={"X-API-KEY": "k"})
    ), patch("app.providers.pluggy.httpx.AsyncClient", return_value=client):
        await provider.create_connect_token("user-123", pluggy_account=PLUGGY_DEFAULT_SET_KEY)

    body = client.post.call_args.kwargs["json"]
    assert body["clientUserId"] == "user-123"
