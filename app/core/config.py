import os
import urllib.parse
from decimal import Decimal

from pydantic import Field, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Mirrored 1:1 in frontend/src/lib/constants.js — change one side, change both (§13.8).
ICON_SET: list[str] = [
    "utensils", "car", "home", "zap", "clapperboard", "shopping-bag",
    "heart-pulse", "tag", "plane", "book-open", "gamepad-2", "gift",
]
PAYMENT_METHODS: list[str] = ["cash", "upi", "card", "netbanking", "other"]
SUPPORTED_CURRENCIES: list[str] = ["INR", "USD", "EUR", "GBP", "AED", "SGD"]
COLOR_PALETTE: list[str] = [
    "#EF4444", "#F97316", "#F59E0B", "#84CC16", "#10B981", "#06B6D4",
    "#3B82F6", "#6366F1", "#8B5CF6", "#D946EF", "#EC4899", "#64748B",
]

# 8 default categories seeded verbatim at registration, in this order (§16.4).
DEFAULT_CATEGORIES: list[tuple[str, str, str]] = [
    ("Food", "#EF4444", "utensils"),
    ("Transport", "#F97316", "car"),
    ("Housing", "#3B82F6", "home"),
    ("Utilities", "#F59E0B", "zap"),
    ("Entertainment", "#8B5CF6", "clapperboard"),
    ("Shopping", "#EC4899", "shopping-bag"),
    ("Health", "#10B981", "heart-pulse"),
    ("Other", "#64748B", "tag"),
]


class Settings(BaseSettings):
    db_host: str = Field(...)
    db_port: int = Field(...)
    db_user: str = Field(...)
    db_password: str = Field(...)
    db_name: str = Field(...)
    db_ca_path: str = Field("ca.pem")

    jwt_secret_key: str = Field(...)
    jwt_access_ttl_min: int = 15
    jwt_refresh_ttl_days: int = 7
    bcrypt_rounds: int = 12
    cors_origins: str = "http://localhost:5173"
    env: str = "local"
    port: int = 8000

    spike_ratio: str = "1.3"
    spike_min_delta: str = "500"

    @computed_field
    @property
    def database_url(self) -> str:
        encoded_pwd = urllib.parse.quote_plus(self.db_password)
        return f"mysql+aiomysql://{self.db_user}:{encoded_pwd}@{self.db_host}:{self.db_port}/{self.db_name}"

    @computed_field
    @property
    def alembic_database_url(self) -> str:
        encoded_pwd = urllib.parse.quote_plus(self.db_password)
        return f"mysql+pymysql://{self.db_user}:{encoded_pwd}@{self.db_host}:{self.db_port}/{self.db_name}?ssl_ca={self.db_ca_path}&ssl_verify_cert=true&ssl_verify_identity=true"

    @computed_field
    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @computed_field
    @property
    def spike_ratio_decimal(self) -> Decimal:
        return Decimal(self.spike_ratio)

    @computed_field
    @property
    def spike_min_delta_decimal(self) -> Decimal:
        return Decimal(self.spike_min_delta)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


if os.path.exists(".env"):
    settings = Settings()
else:
    # Dummy for tests/scaffolding
    class DummySettings:
        database_url = "sqlite+aiosqlite:///dummy.db"
        alembic_database_url = "sqlite:///dummy.db"
        jwt_secret_key = "dummy"
        jwt_access_ttl_min = 15
        jwt_refresh_ttl_days = 7
        bcrypt_rounds = 12
        cors_origins = "http://localhost:5173"
        cors_origins_list = ["http://localhost:5173"]
        env = "local"
        port = 8000
        spike_ratio = "1.3"
        spike_min_delta = "500"
        spike_ratio_decimal = Decimal("1.3")
        spike_min_delta_decimal = Decimal("500")

    settings = DummySettings()
