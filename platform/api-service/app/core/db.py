import ssl

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.core.config import settings


def _async_database_config(raw_url: str):
    """Normalize provider PostgreSQL URLs and TLS options for asyncpg."""
    url = make_url(raw_url)
    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+asyncpg")
    if url.drivername != "postgresql+asyncpg":
        raise ValueError(
            "DATABASE_URL must use PostgreSQL; the API service requires asyncpg"
        )

    # These are libpq URL options, not asyncpg.connect() keyword arguments.
    # Translate sslmode into asyncpg's supported ssl argument so TLS remains on.
    sslmode = url.query.get("sslmode")
    connect_args = {}
    if sslmode is not None:
        mode = str(sslmode).lower()
        if mode == "disable":
            connect_args["ssl"] = False
        elif mode in {"require", "verify-ca", "verify-full", "prefer", "allow"}:
            tls_context = ssl.create_default_context()
            if mode in {"require", "verify-ca"}:
                # Preserve encryption and CA validation without hostname checks.
                tls_context.check_hostname = False
            connect_args["ssl"] = tls_context
        else:
            raise ValueError(f"Unsupported PostgreSQL sslmode: {mode}")

    # asyncpg does not accept libpq-only URL query parameters.
    url = url.difference_update_query(["channel_binding", "sslmode"])
    return url, connect_args


database_url, database_connect_args = _async_database_config(settings.database_url)
engine = create_async_engine(
    database_url,
    connect_args=database_connect_args,
    pool_size=2,
    max_overflow=3,
    pool_pre_ping=True,
    pool_recycle=1800,
)
Base = declarative_base()
SessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
