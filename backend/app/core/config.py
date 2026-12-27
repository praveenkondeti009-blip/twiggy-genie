"""Application configuration.

All settings are sourced from environment variables (optionally via a ``.env``
file). No secret is hardcoded: local-development defaults exist only for
non-sensitive values so the project can boot out of the box.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime settings for the Twiggy Genie API."""

    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application ---
    app_name: str = "Twiggy Genie API"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = True
    api_prefix: str = "/api"

    # --- Server ---
    host: str = "127.0.0.1"
    port: int = 8000

    # --- CORS (comma-separated origins) ---
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- Database ---
    # Either provide a full DATABASE_URL, or the discrete parts below.
    database_url: str | None = None
    postgres_user: str = "twiggy"
    postgres_password: str = "twiggy"
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "twiggy_genie"

    # --- Authentication ---
    # Must be provided via the environment in non-development environments.
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60

    # --- AI agent (Gemini) ---
    # The key may be supplied as GEMINI_API_KEY (backend/.env convention) or
    # GOOGLE_API_KEY (the variable the Google SDKs read natively). Both are
    # accepted so the two .env files can coexist without conflict.
    google_api_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "GEMINI_API_KEY", "GOOGLE_API_KEY", "google_api_key", "gemini_api_key"
        ),
    )
    gemini_model: str = Field(
        default="gemini-3.5-flash-lite",
        validation_alias=AliasChoices("GEMINI_MODEL", "gemini_model"),
    )
    # Per-request timeout (seconds) and how many times safe/idempotent LLM calls
    # may be retried on transient errors (rate limit / 5xx / network).
    gemini_timeout_seconds: float = 45.0
    gemini_max_retries: int = 3
    # Hard cap on agent tool-calling iterations to prevent runaway loops.
    agent_max_iterations: int = 12
    # How many prior transcript messages are replayed into the LLM context.
    chat_history_limit: int = 20
    # Cost rates (USD per 1M tokens). Default 0 = record tokens only; set these
    # via the environment to also record a monetary estimate.
    gemini_cost_input_per_1m: float = 0.0
    gemini_cost_output_per_1m: float = 0.0

    # --- Delivery ETA ---
    # Assumed average travel speed (km/h) for the deterministic ETA estimate.
    eta_travel_speed_kmh: float = 25.0
    # Fixed handling/dispatch buffer added to every delivery estimate (minutes).
    eta_handling_buffer_minutes: int = 5
    # Distance used when no user location is supplied (km).
    eta_default_distance_km: float = 4.0

    # --- Fees & taxes (all in whole rupees) ---
    delivery_fee: int = 30
    platform_fee: int = 10
    tax_rate_percent: float = 5.0

    # --- Cart limits ---
    max_item_quantity: int = 20
    max_cart_distinct_items: int = 30

    # --- Catalog response cache ---
    # The seeded catalog is static reference data, so catalog list/search
    # responses are cached in-process. This keeps Browse responsive when the
    # database is remote (a hosted PostgreSQL adds a full round-trip per query)
    # without changing filtering or guardrail behaviour — the cache key includes
    # the effective (post-guardrail) parameters.
    catalog_cache_enabled: bool = True
    catalog_cache_ttl_seconds: int = 300

    # --- Database keepalive ---
    # Periodically runs a trivial query so a serverless database (e.g. Neon,
    # which suspends idle compute) stays warm; without this the first request
    # after an idle period pays a multi-second cold-connection penalty.
    db_keepalive_enabled: bool = True
    db_keepalive_interval_seconds: int = 240

    # --- Orders & confirmation ---
    high_value_order_threshold: int = 2000
    confirmation_ttl_seconds: int = 180

    # --- MCP server (Streamable HTTP) ---
    mcp_streamable_path: str = "/mcp"
    # Public base URL of this service, used for the MCP issuer/resource metadata.
    mcp_base_url: str = "http://localhost:8000"
    # DNS-rebinding protection is off by default so remote MCP clients and the
    # MCP Inspector can connect by host/IP. Enable in production and list hosts.
    mcp_dns_rebinding_protection: bool = False
    mcp_allowed_hosts: str = "localhost,127.0.0.1"
    mcp_allowed_origins: str = "http://localhost,http://127.0.0.1"

    # --- Evaluation token endpoint ---
    eval_token_rate_limit_per_minute: int = 120
    eval_token_expire_minutes: int = 720

    # --- Order status simulation ---
    order_simulation_enabled: bool = True
    order_simulation_tick_seconds: int = 5
    # Cumulative seconds from placement at which each stage begins.
    order_stage_accept_seconds: int = 5
    order_stage_prepare_seconds: int = 15
    order_stage_out_for_delivery_seconds: int = 30
    order_stage_deliver_seconds: int = 45

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def mcp_issuer_url(self) -> str:
        return self.mcp_base_url.rstrip("/")

    @property
    def mcp_resource_url(self) -> str:
        return f"{self.mcp_issuer_url}{self.mcp_streamable_path}"

    @property
    def mcp_allowed_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.mcp_allowed_hosts.split(",") if h.strip()]

    @property
    def mcp_allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.mcp_allowed_origins.split(",") if o.strip()]

    @property
    def sqlalchemy_database_uri(self) -> str:
        if self.database_url:
            return self.database_url
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}


@lru_cache
def get_settings() -> Settings:
    """Return a cached ``Settings`` instance."""
    return Settings()


settings = get_settings()
