"""Isolated, read-only public editorial API for Shopnoltd."""

from contextlib import asynccontextmanager
from datetime import datetime
import os

import asyncpg
from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict


LIST_SQL = """
SELECT id, title, slug, excerpt, content, cover_image, status,
       published_at, created_at, updated_at
FROM blog_posts
WHERE status = 'published'
ORDER BY published_at DESC
LIMIT 20 OFFSET 0
"""

DETAIL_SQL = """
SELECT id, title, slug, excerpt, content, cover_image, status,
       published_at, created_at, updated_at
FROM blog_posts
WHERE status = 'published' AND slug = $1
LIMIT 1
"""


class BlogPostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    slug: str
    excerpt: str | None = None
    content: str
    cover_image: str | None = None
    status: str
    published_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_url = os.getenv("EDITORIAL_DATABASE_URL", "").strip()
    if not database_url:
        raise RuntimeError("EDITORIAL_DATABASE_URL must be configured")
    # This setting makes every connection read-only at the PostgreSQL session
    # level. Production must additionally use a database role with SELECT-only
    # grants on the editorial tables.
    pool = await asyncpg.create_pool(
        dsn=database_url,
        ssl="require",
        min_size=1,
        max_size=3,
        command_timeout=5,
        timeout=5,
        server_settings={
            "default_transaction_read_only": "on",
            "application_name": "shopnoltd-editorial-read-api",
        },
    )
    app.state.pool = pool
    try:
        yield
    finally:
        await pool.close()


app = FastAPI(
    title="Shopnoltd Editorial Read API",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)


@app.middleware("http")
async def security_and_cache_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = (
        "public, max-age=60, stale-while-revalidate=300"
        if request.url.path.rstrip("/") == "/api/v2/blog"
        else "public, max-age=300, stale-while-revalidate=600"
    )
    return response


@app.get("/healthz", include_in_schema=False)
async def healthz():
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
async def readyz(request: Request):
    # Do not report ready merely because PostgreSQL accepts connections. The
    # candidate origin is useful only when the exact, read-only editorial
    # schema it serves is present. This is a read-only metadata check.
    required_columns = [
        "id", "title", "slug", "excerpt", "content", "cover_image",
        "status", "published_at", "created_at", "updated_at",
    ]
    try:
        async with request.app.state.pool.acquire() as connection:
            compatible = await connection.fetchval(
                """
                SELECT
                    to_regclass('public.blog_posts') IS NOT NULL
                    AND (
                        SELECT count(*) = 10
                        FROM information_schema.columns
                        WHERE table_schema = 'public'
                          AND table_name = 'blog_posts'
                          AND column_name = ANY($1::text[])
                    )
                    AND current_setting('transaction_read_only') = 'on'
                """,
                required_columns,
            )
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Editorial database unavailable") from exc
    if not compatible:
        raise HTTPException(status_code=503, detail="Editorial database schema is not compatible")
    return {"status": "ready"}


@app.api_route("/api/v2/blog", methods=["GET", "HEAD"], response_model=list[BlogPostOut])
async def list_published_posts(
    request: Request,
):
    if request.method == "HEAD":
        return Response(status_code=200)
    try:
        rows = await request.app.state.pool.fetch(LIST_SQL)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Editorial content temporarily unavailable") from exc
    return [dict(row) for row in rows]


@app.api_route("/api/v2/blog/{slug}", methods=["GET", "HEAD"], response_model=BlogPostOut)
async def get_published_post(slug: str, request: Request):
    if request.method == "HEAD":
        try:
            exists = await request.app.state.pool.fetchval(
                "SELECT EXISTS (SELECT 1 FROM blog_posts WHERE status = 'published' AND slug = $1)",
                slug,
            )
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Editorial content temporarily unavailable") from exc
        if not exists:
            raise HTTPException(status_code=404, detail="blog post not found")
        return Response(status_code=200)
    try:
        row = await request.app.state.pool.fetchrow(DETAIL_SQL, slug)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Editorial content temporarily unavailable") from exc
    if row is None:
        raise HTTPException(status_code=404, detail="blog post not found")
    return dict(row)
