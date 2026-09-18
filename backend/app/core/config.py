import os
import re
from dataclasses import dataclass
from functools import lru_cache
from os import getenv
from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Use the same environment variable that systemd uses: https://systemd.io/CREDENTIALS/
# If not defined, defaults to docker secrets defaults (https://docs.docker.com/compose/how-tos/use-secrets/)
CREDENTIALS_DIRECTORY: list[Path] = [
    Path(p) for p in getenv("CREDENTIALS_DIRECTORY", "/run/secrets").split(":") if p
]

# The key of the primary Pluggy credential set. Connections linked before
# multi-account support carry no key in their stored credentials, so this is
# also the value the provider falls back to — those items belong to the
# original PLUGGY_CLIENT_ID/SECRET application.
PLUGGY_DEFAULT_SET_KEY = "default"

# Additional Pluggy credential sets are declared with an integer suffix, e.g.
# PLUGGY_CLIENT_ID_2 / PLUGGY_CLIENT_SECRET_2 / PLUGGY_LABEL_2. The suffix
# becomes the set's stable key ("2", "3", ...). Matched against os.environ
# directly because the Settings model uses extra="ignore" and would otherwise
# drop these undeclared vars.
_PLUGGY_INDEXED_CLIENT_ID_RE = re.compile(r"^PLUGGY_CLIENT_ID_(\d+)$")


@dataclass(frozen=True)
class PluggyCredentialSet:
    """One Pluggy application's API credentials.

    `key` is the stable identifier persisted on a BankConnection so later
    syncs authenticate against the same Pluggy application that owns the item.
    `label` is a human-friendly name shown in the connect dialog; it never
    carries a secret and defaults to the key when unset.
    """

    key: str
    client_id: str
    client_secret: SecretStr
    label: str


class Settings(BaseSettings):
    # App
    app_name: str = "Securo"
    debug: bool = False

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/securo"

    # Auth
    secret_key: SecretStr = SecretStr("change-me-in-production")
    local_auth_enabled: bool = True
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24  # 24 hours

    # Pluggy
    pluggy_client_id: str = ""
    pluggy_client_secret: SecretStr = SecretStr("")
    # Human-friendly name for the primary Pluggy account, shown in the connect
    # dialog when more than one Pluggy credential set is configured. Additional
    # sets are declared with an integer suffix (PLUGGY_CLIENT_ID_2, ...); see
    # pluggy_credential_sets(). Empty falls back to the set's key.
    pluggy_label: str = ""
    # Empty means "derive from FRONTEND_URL" (see BankProvider.redirect_uri).
    # Set explicitly only when the URL registered in the provider dashboard
    # differs from where the app is served.
    pluggy_oauth_redirect_uri: str = ""

    # Enable Banking (European PSD2 banks)
    enable_banking_app_id: str = ""
    enable_banking_private_key: SecretStr = SecretStr("")  # raw PEM; supports \n-escaped envs
    enable_banking_private_key_file: str = ""  # path to PEM file; takes precedence
    enable_banking_api_url: str = "https://api.enablebanking.com"
    enable_banking_oauth_redirect_uri: str = ""  # empty derives from FRONTEND_URL

    # SimpleFIN Bridge (US/intl banks, paste-a-token flow). Off by default.
    # The bridge URL defaults to the beta/sandbox host so users can test with
    # the demo token; flip to https://bridge.simplefin.org for production.
    simplefin_enabled: bool = False
    simplefin_api_url: str = "https://beta-bridge.simplefin.org"

    # Frontend
    frontend_url: str = "http://localhost:5173"

    # WebAuthn / passkeys
    webauthn_rp_name: str = "Securo"
    # Empty means the RP ID follows the domain the browser is on, which is what
    # most deployments want. Set it to pin passkeys to one domain (e.g.
    # securo.example.com); requests from other origins are then rejected.
    webauthn_rp_id: str = ""
    # Empty means the expected origin follows the browser. Only set this when the
    # app is reached at exactly one origin and you want it enforced.
    webauthn_origin: str = ""
    webauthn_challenge_ttl_seconds: int = 300

    # Defaults
    default_currency: str = "USD"  # fallback currency when user preference is unavailable

    # FX Rates
    openexchangerates_app_id: str = ""
    supported_currencies: str = "USD,EUR,GBP,BRL,CAD,AUD,CHF,ARS,JPY,MXN,INR,SEK,DKK,NOK,PLN,CZK,HUF,RON,CRC,IDR,COP,CLP,DOP,RUB,GTQ,PHP,UAH,NZD,VND,SGD,AZN,TRY,PKR,MDL,AED,THB,EGP,MYR,CNY,SAR,QAR,JMD"  # comma-separated list
    fx_sync_mode: str = "on_demand"  # "on_demand" or "scheduled"

    # Storage
    storage_provider: str = "local"  # "local" or "s3"
    storage_local_path: str = "./data/attachments"
    storage_max_file_size_mb: int = 10
    storage_allowed_extensions: str = "jpg,jpeg,png,webp,gif,heic,pdf"
    storage_max_attachments_per_transaction: int = 10
    # An invoice gathers more paper than a transaction does: the bill, the
    # fiscal document, a receipt, the contract behind it, and a correction
    # of any of them.
    storage_max_attachments_per_invoice: int = 20

    # S3 Storage (for future use)
    storage_s3_bucket: str = ""
    storage_s3_region: str = ""
    storage_s3_access_key: SecretStr = SecretStr("")
    storage_s3_secret_key: SecretStr = SecretStr("")
    storage_s3_endpoint_url: str = ""  # for S3-compatible services (MinIO, DigitalOcean Spaces)

    # Registration
    registration_enabled: bool = True

    # OIDC login (works with Authentik, Pocket ID, and other standard OIDC providers)
    oidc_enabled: bool = False
    oidc_provider_name: str = "OIDC"
    oidc_discovery_url: str = (
        ""  # e.g. https://auth.example.com/application/o/securo/.well-known/openid-configuration
    )
    oidc_client_id: str = ""
    oidc_client_secret: SecretStr = SecretStr("")
    oidc_redirect_uri: str = ""  # defaults to {FRONTEND_URL}/api/auth/oidc/callback
    oidc_scopes: str = "openid email profile"
    oidc_auto_register: bool = True
    oidc_existing_user_link_mode: str = "disabled"  # disabled|verified_email|email
    oidc_require_verified_email: bool = True
    oidc_sync_roles: bool = False
    oidc_roles_claim: str = "groups"
    oidc_admin_roles: str = ""  # comma-separated provider roles/groups that grant Securo admin
    oidc_workspace_role_map: str = ""  # JSON: {"provider-role": "owner|editor|viewer"}

    # Celery
    redis_url: str = "redis://localhost:6379/0"

    # Reverse-proxy trust for client-IP-based rate limiting. 0 (default) means
    # request.client.host is used as-is, which is only correct when nothing
    # sits between the client and this service. In the shipped docker-compose
    # topology the backend is reached through the bundled nginx frontend, so
    # request.client.host is always nginx's container address. Set this to the
    # number of trusted reverse proxies in front of the backend (usually 1) to
    # derive the client IP from X-Forwarded-For instead, trusting only that
    # many hops from the right; a chain shorter than expected is not trusted.
    trusted_proxy_hops: int = 0

    # Logo size for market-priced asset icons. The logo URL is built from
    # the company website we get from the market-price provider; no API
    # key or third-party account is required. Defaults to 128×128 which
    # is what Google's favicon service caps at before upscaling.
    logo_size: int = 128

    # Brazilian Treasury bond prices (official Tesouro Transparente CSV).
    # On by default since most users are Brazilian; the official CSV is only
    # fetched when someone actually searches a bond, and the UI pre-warm is
    # gated to Brazilian users, so non-Brazilian installs pay ~zero cost.
    # Set TESOURO_DIRETO_ENABLED=false to fully disable (e.g. to avoid the
    # external dependency on the Brazilian government endpoint).
    tesouro_direto_enabled: bool = True

    @property
    def oidc_login_available(self) -> bool:
        return bool(self.oidc_enabled and self.oidc_client_id and self.oidc_discovery_url)

    def pluggy_credential_sets(self) -> dict[str, PluggyCredentialSet]:
        """All configured Pluggy credential sets, keyed by their stable key.

        The primary set (key "default") comes from PLUGGY_CLIENT_ID/SECRET/LABEL.
        Additional sets are discovered from the process environment as
        PLUGGY_CLIENT_ID_<n> / PLUGGY_CLIENT_SECRET_<n> / PLUGGY_LABEL_<n>, with
        <n> becoming the key. Only sets with a non-empty client_id are returned,
        so an operator with a single account sees exactly one entry (or none,
        when Pluggy is not configured at all). Insertion order is default first,
        then numeric ascending, so the connect dialog lists them predictably.
        """
        sets: dict[str, PluggyCredentialSet] = {}
        if self.pluggy_client_id:
            sets[PLUGGY_DEFAULT_SET_KEY] = PluggyCredentialSet(
                key=PLUGGY_DEFAULT_SET_KEY,
                client_id=self.pluggy_client_id,
                client_secret=self.pluggy_client_secret,
                label=self.pluggy_label or PLUGGY_DEFAULT_SET_KEY,
            )

        indexed: list[tuple[int, str, str, str]] = []
        for name, value in os.environ.items():
            match = _PLUGGY_INDEXED_CLIENT_ID_RE.match(name)
            if not match or not value:
                continue
            suffix = match.group(1)
            secret = os.environ.get(f"PLUGGY_CLIENT_SECRET_{suffix}", "")
            label = os.environ.get(f"PLUGGY_LABEL_{suffix}", "") or suffix
            indexed.append((int(suffix), value, secret, label))

        for suffix_num, client_id, secret, label in sorted(indexed, key=lambda t: t[0]):
            key = str(suffix_num)
            sets[key] = PluggyCredentialSet(
                key=key,
                client_id=client_id,
                client_secret=SecretStr(secret),
                label=label,
            )
        return sets

    def get_pluggy_credential_set(
        self, key: str | None = None
    ) -> PluggyCredentialSet:
        """Resolve a Pluggy credential set by key, falling back to the default.

        An unknown or missing key resolves to the primary set so connections
        stored before multi-account support (no key persisted) keep working.
        Raises ValueError only when Pluggy is not configured at all — a
        genuine misconfiguration the caller should surface, not paper over.
        """
        sets = self.pluggy_credential_sets()
        if not sets:
            raise ValueError("No Pluggy credentials are configured")
        if key and key in sets:
            return sets[key]
        if PLUGGY_DEFAULT_SET_KEY in sets:
            return sets[PLUGGY_DEFAULT_SET_KEY]
        # No default set (only indexed sets configured); use the first one.
        return next(iter(sets.values()))

    @model_validator(mode="after")
    def validate_auth_settings(self) -> "Settings":
        if not self.local_auth_enabled and not self.oidc_login_available:
            missing = []
            if not self.oidc_enabled:
                missing.append("OIDC_ENABLED=true")
            if not self.oidc_client_id:
                missing.append("OIDC_CLIENT_ID")
            if not self.oidc_discovery_url:
                missing.append("OIDC_DISCOVERY_URL")
            raise ValueError(
                "LOCAL_AUTH_ENABLED=false requires a complete OIDC configuration; "
                f"missing: {', '.join(missing)}"
            )
        return self

    # The CWD-relative ".env" is kept for backward compatibility; the anchored
    # backend/.env guarantees the API and the Celery worker/beat resolve the
    # same file no matter which working directory each service is launched
    # from (a systemd unit without WorkingDirectory= used to leave the worker
    # with default settings, silently disabling every bank-sync provider).
    #
    # extra="ignore" because the same .env is shared with Docker Compose and with
    # the optional modules: it legitimately holds keys this model doesn't declare
    # (COMPOSE_PROFILES, FRONTEND_PORT, AGENTS_*, ...). Unknown keys coming from
    # the process environment are ignored by pydantic-settings anyway; without
    # this, the very same key written into the .env file aborted startup with
    # "Extra inputs are not permitted".
    model_config = SettingsConfigDict(
        env_file=(".env", Path(__file__).resolve().parents[2] / ".env"),
        secrets_dir=CREDENTIALS_DIRECTORY,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
