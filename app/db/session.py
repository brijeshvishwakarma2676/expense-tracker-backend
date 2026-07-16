import ssl
import os
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.core.config import settings

ssl_ctx = ssl.create_default_context(cafile=settings.db_ca_path) if os.path.exists(settings.db_ca_path) else ssl.create_default_context()

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_recycle=280,
    pool_size=5,
    max_overflow=5,
    connect_args={"ssl": ssl_ctx} if "aiomysql" in settings.database_url else {},
)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
