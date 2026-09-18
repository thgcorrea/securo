"""Service-level tests for threading the Pluggy credential-set key through
handle_oauth_callback and validating it against configured sets.
"""

from unittest.mock import AsyncMock, patch

import pytest
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import PLUGGY_DEFAULT_SET_KEY, PluggyCredentialSet
from app.providers.base import ConnectionData
from app.services.connection_service import handle_oauth_callback


def _configured_sets():
    return {
        PLUGGY_DEFAULT_SET_KEY: PluggyCredentialSet(
            key=PLUGGY_DEFAULT_SET_KEY, client_id="c1",
            client_secret=SecretStr("s1"), label="Primary",
        ),
        "2": PluggyCredentialSet(
            key="2", client_id="c2", client_secret=SecretStr("s2"), label="Spouse",
        ),
    }


@pytest.mark.asyncio
async def test_callback_passes_selected_account_to_provider(
    session: AsyncSession, test_user, test_workspace
):
    mock_provider = AsyncMock()
    mock_provider.handle_oauth_callback = AsyncMock(return_value=ConnectionData(
        external_id="item-2",
        institution_name="Nubank",
        # The real provider stamps this; here we assert the service passes the
        # right key INTO the provider call.
        credentials={"item_id": "item-2", "pluggy_account": "2"},
        accounts=[],
    ))

    settings = AsyncMock()
    settings.pluggy_credential_sets = lambda: _configured_sets()

    with patch("app.services.connection_service.get_provider", return_value=mock_provider), \
         patch("app.core.config.get_settings", return_value=settings), \
         patch("app.services.connection_service.detect_transfer_pairs", new_callable=AsyncMock):
        connection = await handle_oauth_callback(
            session, test_workspace.id, test_user.id, "item-2", "pluggy",
            pluggy_account="2",
        )

    # Provider received the chosen set.
    assert mock_provider.handle_oauth_callback.call_args.kwargs.get("pluggy_account") == "2"
    # And the credentials the provider returned (carrying the key) are stored.
    assert connection.credentials["pluggy_account"] == "2"


@pytest.mark.asyncio
async def test_callback_rejects_unknown_account(
    session: AsyncSession, test_user, test_workspace
):
    mock_provider = AsyncMock()
    settings = AsyncMock()
    settings.pluggy_credential_sets = lambda: _configured_sets()

    with patch("app.services.connection_service.get_provider", return_value=mock_provider), \
         patch("app.core.config.get_settings", return_value=settings):
        with pytest.raises(ValueError, match="Unknown Pluggy account"):
            await handle_oauth_callback(
                session, test_workspace.id, test_user.id, "item-x", "pluggy",
                pluggy_account="99",
            )
    # Never called the provider with a bad key.
    mock_provider.handle_oauth_callback.assert_not_called()


@pytest.mark.asyncio
async def test_callback_default_account_omits_key_from_provider_call(
    session: AsyncSession, test_user, test_workspace
):
    mock_provider = AsyncMock()
    mock_provider.handle_oauth_callback = AsyncMock(return_value=ConnectionData(
        external_id="item-1",
        institution_name="Itau",
        credentials={"item_id": "item-1"},
        accounts=[],
    ))
    settings = AsyncMock()
    settings.pluggy_credential_sets = lambda: _configured_sets()

    with patch("app.services.connection_service.get_provider", return_value=mock_provider), \
         patch("app.core.config.get_settings", return_value=settings), \
         patch("app.services.connection_service.detect_transfer_pairs", new_callable=AsyncMock):
        await handle_oauth_callback(
            session, test_workspace.id, test_user.id, "item-1", "pluggy",
            pluggy_account=None,
        )

    # None => primary account; the service passes no pluggy_account kwarg so
    # the provider defaults to "default".
    assert "pluggy_account" not in mock_provider.handle_oauth_callback.call_args.kwargs
