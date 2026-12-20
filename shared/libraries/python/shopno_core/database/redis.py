"""Shared async Redis client with explicit cloud endpoint support.

Kubernetes deployments may keep using REDIS_HOST/REDIS_PORT. External
runtimes (including Render) must provide REDIS_URL so they never silently
attempt to connect to a cluster-local DNS name.
"""
import os

import redis.asyncio as redis

REDIS_URL = os.getenv("REDIS_URL", "").strip()
IN_KUBERNETES = bool(os.getenv("KUBERNETES_SERVICE_HOST"))

if REDIS_URL:
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
elif IN_KUBERNETES:
    REDIS_HOST = os.getenv("REDIS_HOST", "redis.shopno-data.svc.cluster.local")
    REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
    redis_client = redis.Redis(
        host=REDIS_HOST,
        port=REDIS_PORT,
        decode_responses=True,
    )
else:
    raise RuntimeError(
        "REDIS_URL is required outside Kubernetes; refusing the cluster-local Redis default"
    )
