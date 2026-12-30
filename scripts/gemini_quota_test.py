#!/usr/bin/env python3
"""Run one minimal Gemini API generation request as a provider/quota probe.

Credential handling:
  Set GEMINI_API_KEY in the server process environment using the existing
  Google Gemini provider secret (for example, via the server's secret manager).
  This script does not read Shopnoltd's encrypted database or print the key.

Important: Google's current docs say gemini-3.5-flash is deprecated and its
requests are automatically routed to gemini-3.6-flash. A successful request to
that ID therefore tests the alias route, not a distinct 3.5 serving capacity.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

API_ROOT = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.5-flash"
DEFAULT_PROMPT = "Reply exactly: QUOTA_TEST_OK"
MAX_RESPONSE_BYTES = 64 * 1024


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
    if status == 403:
        return "ACCESS_OR_PROJECT_ELIGIBILITY_ERROR"
    if status == 429:
        return "QUOTA_OR_RATE_LIMIT_ERROR"
    if status == 400:
        return "REQUEST_OR_MODEL_COMPATIBILITY_ERROR"
    if status == 404:
        return "MODEL_OR_ENDPOINT_NOT_FOUND"
    return "REQUEST_FAILED"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send one minimal GenerateContent request using GEMINI_API_KEY."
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
    args = parser.parse_args()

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
        print("ERROR: model ID must not be empty.", file=sys.stderr)
        return 2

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

    status: int
    raw_body: bytes
    try:
        with urllib.request.urlopen(request, timeout=args.timeout) as response:
            status = response.status
            raw_body = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        status = exc.code
        raw_body = exc.read(MAX_RESPONSE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"RESULT: NETWORK_ERROR ({type(exc).__name__})")
        print(f"MODEL_ID: {model}")
        print("No HTTP response was received; quota status is unknown.")
        return 3

    if len(raw_body) > MAX_RESPONSE_BYTES:
        raw_body = raw_body[:MAX_RESPONSE_BYTES]
        body_truncated = True
    else:
        body_truncated = False

    try:
        data: dict[str, Any] = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        data = {}
        body_text = raw_body.decode("utf-8", errors="replace")
    else:
        body_text = ""

    print(f"HTTP_STATUS: {status}")
    print(f"RESULT: {classify_status(status)}")
    print(f"REQUESTED_MODEL_ID: {model}")

    if 200 <= status < 300:
        response_text = extract_text(data)
        if response_text:
            print(f"MODEL_RESPONSE: {response_text[:1000]}")
        else:
            print("MODEL_RESPONSE: (No text candidate returned; inspect response details.)")
        for field in ("modelVersion", "responseId"):
            value = data.get(field)
            if value is not None:
                print(f"{field.upper()}: {value}")
        usage = data.get("usageMetadata")
        if isinstance(usage, dict):
            print("USAGE_METADATA: " + json.dumps(usage, separators=(",", ":")))
        print(
            "NOTE: HTTP 200 confirms generation access for this request; it does not "
            "by itself prove that the request was free or that free-tier eligibility is enabled."
        )
        return 0

    error = data.get("error") if isinstance(data, dict) else None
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

    if status == 403:
        print("HINT: Check the Google project/key, account verification, and free-tier eligibility.")
    elif status == 429:
        print("HINT: Google reported a quota, rate, or spend limit; check the project's AI Studio limits.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
