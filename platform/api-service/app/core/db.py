from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings


def _async_database_url(raw_url: str):
    """Normalize provider PostgreSQL URLs for the asyncpg SQLAlchemy driver."""
    url = make_url(raw_url)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+asyncpg")
    if url.drivername != "postgresql+asyncpg":
        raise ValueError(
            "DATABASE_URL must use PostgreSQL; the API service requires asyncpg"
        )

    # Neon/libpq connection strings may include channel_binding=require.
    # asyncpg does not accept that libpq-only keyword, so remove it before
    # SQLAlchemy passes the remaining query parameters to asyncpg.connect().
    url = url.difference_update_query(["channel_binding"])
    return url


engine = create_async_engine(
    _async_database_url(settings.database_url),
    pool_size=2,
    max_overflow=3,
    pool_pre_ping=True,
    pool_recycle=1800,
)
Base = declarative_base()
SessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
