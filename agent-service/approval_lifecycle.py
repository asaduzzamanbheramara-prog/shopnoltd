"""Approval request lifecycle shared by the Agent service and focused unit tests."""
import asyncio
import time
import uuid


async def ask_approval(ui, tool: str, args: dict, timeout_seconds: float = 120) -> bool:
    """Ask the UI for one approval; acknowledge the server's authoritative outcome."""
    aid = uuid.uuid4().hex
    timeout = max(0.001, float(timeout_seconds))
    expires_at = int(time.time() + timeout)
    await ui.send_json({
        "type": "approval", "id": aid, "tool": tool, "args": args,
        "expires_at": expires_at,
    })
    deadline = time.monotonic() + timeout
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            await ui.send_json({"type": "approval_result", "id": aid, "state": "expired"})
            return False
        try:
            reply = await asyncio.wait_for(ui.receive_json(), timeout=left)
        except asyncio.TimeoutError:
            await ui.send_json({"type": "approval_result", "id": aid, "state": "expired"})
            return False
        if isinstance(reply, dict) and reply.get("type") == "approval" and reply.get("id") == aid:
            if time.monotonic() >= deadline:
                await ui.send_json({"type": "approval_result", "id": aid, "state": "expired"})
                return False
            approved = reply.get("approved") is True
            await ui.send_json({
                "type": "approval_result", "id": aid,
                "state": "allowed" if approved else "denied",
            })
            return approved
