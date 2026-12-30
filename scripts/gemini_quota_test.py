#!/usr/bin/env python3
"""Run a minimal Gemini API generation request as a provider/quota probe.

Credential handling:
  Set GEMINI_API_KEY in the server process environment using the existing
  Google Gemini provider secret (for example, via a secret manager). This script
  does not read Shopnoltd's encrypted database or print the key.

Retry policy:
  Retry at most two times (configurable up to three) for HTTP 408, 429, 500,
  502, 503, 504, and network errors. Honor Retry-After when present; otherwise
  use bounded exponential backoff with jitter. Do not retry 400, 401, 402, 403,
  or 404 responses.

Important: Google's current docs say gemini-3.5-flash is deprecated and its
requests are automatically routed to gemini-3.6-flash. A successful request to
that ID therefore tests the alias route, not a distinct 3.5 serving capacity.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Mapping

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.5-flash"
DEFAULT_PROMPT = "Reply exactly: QUOTA_TEST_OK"
MAX_RESPONSE_BYTES = 64 * 1024
DEFAULT_MAX_RETRIES = 2
MAX_ALLOWED_RETRIES = 3
MAX_RETRY_DELAY_SECONDS = 30.0
RETRYABLE_HTTP_STATUSES = {408, 429, 500, 502, 503, 504}


def extract_text(data: dict[str, Any]) -> str:
    parts: list[str] = []
    for candidate in data.get("candidates", []):
        content = candidate.get("content") or {}
        for part in content.get("parts", []):
            text = part.get("text")
            if isinstance(text, str):
                parts.append(text)
    return "\n".join(parts).strip()


def classify_status(status: int) -> str:
    if 200 <= status < 300:
        return "GENERATION_SUCCEEDED"
    if status == 401:
        return "API_KEY_AUTHENTICATION_ERROR"
    if status == 402:
        return "BILLING_OR_PAYMENT_REQUIRED"
    if status == 403:
        return "ACCESS_OR_PROJECT_ELIGIBILITY_ERROR"
    if status == 429:
        return "QUOTA_OR_RATE_LIMIT_ERROR"
    if status == 400:
        return "REQUEST_OR_MODEL_COMPATIBILITY_ERROR"
    if status == 404:
        return "MODEL_OR_ENDPOINT_NOT_FOUND"
    if status in RETRYABLE_HTTP_STATUSES:
        return "RETRYABLE_HTTP_ERROR"
    return "REQUEST_FAILED"


def parse_retry_after(headers: Mapping[str, Any]) -> float | None:
    """Return Retry-After as seconds, supporting seconds or an HTTP date."""
    raw = headers.get("Retry-After")
    if raw is None:
        return None
    value = str(raw).strip()
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def calculate_retry_delay(attempt_index: int, headers: Mapping[str, Any]) -> float | None:
    """Use Retry-After when safe; otherwise use capped exponential backoff + jitter.

    Returning None means the Retry-After delay exceeds the configured cap, so
    the script stops instead of retrying earlier than the server requested.
    """
    retry_after = parse_retry_after(headers)
    if retry_after is not None:
        if retry_after > MAX_RETRY_DELAY_SECONDS:
            return None
        jitter_cap = min(1.0, MAX_RETRY_DELAY_SECONDS - retry_after, retry_after * 0.1)
        return retry_after + random.uniform(0.0, max(0.0, jitter_cap))

    base_delay = min(2.0**attempt_index, MAX_RETRY_DELAY_SECONDS)
    jitter_cap = min(1.0, MAX_RETRY_DELAY_SECONDS - base_delay)
    jitter = random.uniform(0.0, max(0.0, jitter_cap))
    return min(MAX_RETRY_DELAY_SECONDS, base_delay + jitter)


def read_limited(stream: Any) -> tuple[bytes, bool]:
    body = stream.read(MAX_RESPONSE_BYTES + 1)
    truncated = len(body) > MAX_RESPONSE_BYTES
    return body[:MAX_RESPONSE_BYTES], truncated


def parse_json_body(raw_body: bytes) -> tuple[dict[str, Any], str]:
    try:
        value = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}, raw_body.decode("utf-8", errors="replace")
    return (value if isinstance(value, dict) else {}), ""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send a minimal GenerateContent probe using GEMINI_API_KEY."
    )
    parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"Google Gemini model ID (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="HTTP timeout in seconds (default: 30)",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=DEFAULT_MAX_RETRIES,
        help=f"Bounded retries for transient errors (0-{MAX_ALLOWED_RETRIES}; default: {DEFAULT_MAX_RETRIES})",
    )
    args = parser.parse_args()

    if args.max_retries < 0 or args.max_retries > MAX_ALLOWED_RETRIES:
        parser.error(f"--max-retries must be between 0 and {MAX_ALLOWED_RETRIES}")
    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print(
            "ERROR: GEMINI_API_KEY is not set. Inject the existing provider key "
            "through the server's secret manager; do not put it in source code or logs.",
            file=sys.stderr,
        )
        return 2

    model = args.model.strip()
    if not model:
        parser.error("model ID must not be empty")

    encoded_model = urllib.parse.quote(model, safe="-")
    url = f"{API_ROOT}/{encoded_model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": DEFAULT_PROMPT}]}],
        "generationConfig": {"maxOutputTokens": 16},
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )

    status: int | None = None
    raw_body = b""
    body_truncated = False
    response_headers: Mapping[str, Any] = {}
    last_network_error: Exception | None = None
    retries_used = 0

    for attempt_index in range(args.max_retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=args.timeout) as response:
                status = response.status
                response_headers = response.headers
                raw_body, body_truncated = read_limited(response)
            break
        except urllib.error.HTTPError as exc:
            status = exc.code
            response_headers = exc.headers or {}
            raw_body, body_truncated = read_limited(exc)
            if status not in RETRYABLE_HTTP_STATUSES or attempt_index >= args.max_retries:
                break
            delay = calculate_retry_delay(attempt_index, response_headers)
            if delay is None:
                print(
                    f"RETRY_STOP: Retry-After exceeds {MAX_RETRY_DELAY_SECONDS:g}s cap; "
                    "stopping rather than retrying early.",
                    file=sys.stderr,
                )
                break
            retries_used += 1
            print(
                f"RETRY: HTTP {status}; attempt {retries_used}/{args.max_retries} "
                f"after {delay:.2f}s.",
                file=sys.stderr,
            )
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            last_network_error = exc
            status = None
            raw_body = b""
            body_truncated = False
            if attempt_index >= args.max_retries:
                break
            delay = calculate_retry_delay(attempt_index, {})
            retries_used += 1
            print(
                f"RETRY: network error ({type(exc).__name__}); "
                f"attempt {retries_used}/{args.max_retries} after {delay:.2f}s.",
                file=sys.stderr,
            )
            time.sleep(delay)

    print(f"REQUESTED_MODEL_ID: {model}")
    print(f"RETRIES_USED: {retries_used}")

    if status is None:
        print(f"RESULT: NETWORK_ERROR ({type(last_network_error).__name__})")
        print("No HTTP response was received; quota status is unknown.")
        return 3

    data, body_text = parse_json_body(raw_body)
    print(f"HTTP_STATUS: {status}")
    print(f"RESULT: {classify_status(status)}")

    if 200 <= status < 300:
        response_text = extract_text(data)
        if response_text:
            print(f"MODEL_RESPONSE: {response_text[:1000]}")
        else:
            print("MODEL_RESPONSE: (No text candidate returned; inspect response details.)")
        for field in ("modelVersion", "responseId"):
            value = data.get(field)
            if value is not None:
                label = {"modelVersion": "MODEL_VERSION", "responseId": "RESPONSE_ID"}[field]
                print(f"{label}: {value}")
        usage = data.get("usageMetadata")
        if isinstance(usage, dict):
            print("USAGE_METADATA: " + json.dumps(usage, separators=(",", ":")))
        print(
            "NOTE: HTTP 200 confirms generation access for this request; it does not "
            "by itself prove that the request was free or that free-tier eligibility is enabled."
        )
        return 0

    error = data.get("error")
    if isinstance(error, dict):
        print(f"ERROR_STATUS: {error.get('status', 'unknown')}")
        message = error.get("message")
        if isinstance(message, str):
            print(f"ERROR_MESSAGE: {message[:2000]}")
        details = error.get("details")
        if details is not None:
            print("ERROR_DETAILS: " + json.dumps(details, ensure_ascii=False)[:3000])
    elif body_text:
        print(f"ERROR_BODY: {body_text[:2000]}")
    if body_truncated:
        print("NOTE: Error response was truncated.")

    if status == 401:
        print("HINT: Verify the API key is valid for Gemini API; the key value is never logged here.")
    elif status == 402:
        print("HINT: Check Google billing or prepay status for the associated project.")
    elif status == 403:
        print("HINT: Check project access, account verification, and free-tier eligibility.")
    elif status == 429:
        print(
            "HINT: Google uses 429 for quota/rate/spend limits. This script has exhausted "
            "its bounded retries; inspect the error details and the project's AI Studio limits."
        )
    elif status in (400, 404):
        print("HINT: Correct the request or model ID; these client errors are not retried.")
    elif status in RETRYABLE_HTTP_STATUSES:
        print("HINT: A transient HTTP error persisted after bounded retries.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
