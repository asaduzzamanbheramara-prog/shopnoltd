import os

from app.core.backfill_guard import require_backfill_confirmation


def test_backfill_requires_explicit_confirmation_by_default():
    previous = os.environ.pop("BACKFILL_CONFIRM", None)
    try:
        try:
            require_backfill_confirmation()
        except RuntimeError as exc:
            assert "BACKFILL_CONFIRM=true" in str(exc)
        else:
            raise AssertionError("Backfill must be blocked without explicit confirmation.")
    finally:
        if previous is not None:
            os.environ["BACKFILL_CONFIRM"] = previous


def test_backfill_accepts_explicit_confirmation():
    previous = os.environ.get("BACKFILL_CONFIRM")
    os.environ["BACKFILL_CONFIRM"] = "true"
    try:
        require_backfill_confirmation()
    finally:
        if previous is None:
            os.environ.pop("BACKFILL_CONFIRM", None)
        else:
            os.environ["BACKFILL_CONFIRM"] = previous
