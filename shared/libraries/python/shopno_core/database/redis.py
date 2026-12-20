"""Shared async Redis client with explicit endpoint configuration.

Kubernetes deployments may use REDIS_HOST/REDIS_PORT, including the
cluster-local default. External runtimes must provide REDIS_URL or an
explicit REDIS_HOST; never silently assume Kubernetes DNS outside a cluster.
"""
import os

import redis.asyncio as redis

REDIS_URL = os.getenv("REDIS_URL", "").strip()
REDIS_HOST = os.getenv("REDIS_HOST", "").strip()
IN_KUBERNETES = bool(os.getenv("KUBERNETES_SERVICE_HOST"))

if REDIS_URL:
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
elif IN_KUBERNETES or REDIS_HOST:
    host = REDIS_HOST or "redis.shopno-data.svc.cluster.local"
    port = int(os.getenv("REDIS_PORT", "6379"))
    redis_client = redis.Redis(
        host=host,
        port=port,
        decode_responses=True,
    )
else:
    raise RuntimeError(
        "REDIS_URL or an explicit REDIS_HOST is required outside Kubernetes; "
        "refusing the cluster-local Redis default"
    )
