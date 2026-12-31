from fastapi import APIRouter, Request

from app.services.services import health

router = APIRouter()


@router.get("/services")
async def services(request: Request):
    return await health(request)


@router.get("/cluster")
async def cluster(request: Request):
    h = await health(request)
    return {"status": "ok" if all(v == "ok" for v in h.values()) else "degraded", "services": h}
