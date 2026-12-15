import os


def require_backfill_confirmation() -> None:
    confirmation = os.environ.get("BACKFILL_CONFIRM", "").strip().lower()
    if confirmation not in {"1", "true", "yes"}:
        raise RuntimeError(
            "Existing-user backfill is disabled by default; set "
            "BACKFILL_CONFIRM=true only after explicit approval and a verified backup."
        )
