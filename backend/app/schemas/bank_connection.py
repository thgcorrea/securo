import uuid
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict


class BankConnectionBase(BaseModel):
    provider: str
    institution_name: str


class ConnectionInstitutionRead(BaseModel):
    """One institution reached through a connection (issue #345). Distinct
    from InstitutionRead below, which is a provider's connectable-bank
    catalog entry, not a linked institution."""

    name: str
    logo_url: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class BankConnectionRead(BankConnectionBase):
    id: uuid.UUID
    user_id: uuid.UUID
    external_id: str
    display_name: Optional[str] = None
    logo_url: Optional[str] = None
    settings: Optional[dict] = None
    status: str
    last_sync_at: Optional[datetime] = None
    created_at: datetime
    # Institutions this link spans. Empty for providers that are one
    # institution per connection — institution_name above covers those.
    institutions: list[ConnectionInstitutionRead] = []

    model_config = ConfigDict(from_attributes=True)


class OAuthUrlRequest(BaseModel):
    provider: str = "pluggy"
    flow_params: Optional[dict] = None


class OAuthUrlResponse(BaseModel):
    url: str


class OAuthCallbackRequest(BaseModel):
    code: str
    state: Optional[str] = None
    provider: Optional[str] = None
    sync_assets: Optional[bool] = None
    reconnect_connection_id: Optional[uuid.UUID] = None
    # Which Pluggy credential set (application) the item was linked under.
    # None/"default" targets the primary PLUGGY_CLIENT_ID account; other
    # values name an indexed set (see Settings.pluggy_credential_sets()).
    pluggy_account: Optional[str] = None


class ReauthUrlResponse(BaseModel):
    url: str


class InstitutionRead(BaseModel):
    name: str
    display_name: str
    country: str
    logo: Optional[str] = None
    bic: Optional[str] = None
    psu_types: list[str] = []
    max_consent_days: Optional[int] = None
    max_history_days: Optional[int] = None


class InstitutionListResponse(BaseModel):
    countries: list[str]
    institutions: list[InstitutionRead]


class ConnectTokenRequest(BaseModel):
    provider: str = "pluggy"
    # Which Pluggy credential set to mint the widget token against. None uses
    # the primary account; ignored by non-Pluggy providers.
    pluggy_account: Optional[str] = None


class ConnectTokenResponse(BaseModel):
    access_token: str


class PluggyAccountRead(BaseModel):
    """One configured Pluggy credential set, safe for the frontend picker.
    Never carries the client secret — only the stable key and display label."""

    key: str
    label: str


class PluggyAccountListResponse(BaseModel):
    accounts: list[PluggyAccountRead]


class ReconnectTokenResponse(BaseModel):
    access_token: str


class ConnectionSettingsUpdate(BaseModel):
    display_name: Optional[str] = None
    payee_source: Optional[Literal["auto", "merchant", "payment_data", "description", "none"]] = None
    import_pending: Optional[bool] = None
    sync_assets: Optional[bool] = None
