import contextlib
import io
import json
import os
from email.message import Message
from email.utils import format_datetime
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
import urllib.error
from unittest.mock import patch


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import gemini_quota_test as probe  # noqa: E402


class FakeResponse:
    def __init__(self, status=200, body=b"{}", headers=None):
        self.status = status
        self.headers = Message()
        for name, value in (headers or {}).items():
            self.headers[name] = value
        self._body = io.BytesIO(body)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def read(self, size=-1):
        return self._body.read(size)


def response_body(text="QUOTA_TEST_OK", model_version="gemini-test"):
    return json.dumps(
        {
            "candidates": [{"content": {"parts": [{"text": text}]}}],
            "modelVersion": model_version,
            "responseId": "test-response-id",
            "usageMetadata": {"promptTokenCount": 5, "candidatesTokenCount": 2},
        }
    ).encode("utf-8")


def make_http_error(status, headers=None, error_status=None, message=None):
    status_text = error_status or {
        401: "UNAUTHENTICATED",
        402: "FAILED_PRECONDITION",
        403: "PERMISSION_DENIED",
        429: "RESOURCE_EXHAUSTED",
    }.get(status, "MOCK_ERROR")
    body = json.dumps(
        {
            "error": {
                "code": status,
                "status": status_text,
                "message": message or f"mock response for HTTP {status}",
                "details": [{"reason": "mock-detail", "status": status_text}],
            }
        }
    ).encode("utf-8")
    header_message = Message()
    for name, value in (headers or {}).items():
        header_message[name] = value
    return urllib.error.HTTPError(
        "https://generativelanguage.googleapis.com/mock",
        status,
        f"mock HTTP {status}",
        header_message,
        io.BytesIO(body),
    )


class GeminiQuotaProbeUnitTests(unittest.TestCase):
    def run_probe(self, side_effect, args=(), api_key="test-key"):
        stdout = io.StringIO()
        stderr = io.StringIO()
        environment = {"GEMINI_API_KEY": api_key} if api_key is not None else {}
        with patch.dict(os.environ, environment, clear=api_key is None):
            with patch.object(sys, "argv", ["gemini_quota_test.py", *args]):
                with patch.object(
                    probe.urllib.request, "urlopen", side_effect=side_effect
                ) as urlopen_mock:
                    with patch.object(probe.time, "sleep") as sleep_mock:
                        with contextlib.redirect_stdout(stdout):
                            with contextlib.redirect_stderr(stderr):
                                exit_code = probe.main()
        return (
            exit_code,
            stdout.getvalue(),
            stderr.getvalue(),
            urlopen_mock,
            sleep_mock,
        )

    def test_status_classification_covers_success_client_quota_and_server_errors(self):
        cases = {
            200: "GENERATION_SUCCEEDED",
            201: "GENERATION_SUCCEEDED",
            400: "REQUEST_OR_MODEL_COMPATIBILITY_ERROR",
            401: "API_KEY_AUTHENTICATION_ERROR",
            402: "BILLING_OR_PAYMENT_REQUIRED",
            403: "ACCESS_OR_PROJECT_ELIGIBILITY_ERROR",
            404: "MODEL_OR_ENDPOINT_NOT_FOUND",
            408: "RETRYABLE_HTTP_ERROR",
            429: "QUOTA_OR_RATE_LIMIT_ERROR",
            500: "RETRYABLE_HTTP_ERROR",
            502: "RETRYABLE_HTTP_ERROR",
            503: "RETRYABLE_HTTP_ERROR",
            504: "RETRYABLE_HTTP_ERROR",
            418: "REQUEST_FAILED",
            501: "REQUEST_FAILED",
        }
        for status, expected in cases.items():
            with self.subTest(status=status):
                self.assertEqual(probe.classify_status(status), expected)

    def test_retry_after_parses_seconds_http_dates_and_invalid_values(self):
        self.assertIsNone(probe.parse_retry_after({}))
        self.assertIsNone(probe.parse_retry_after({"Retry-After": "  "}))
        self.assertEqual(probe.parse_retry_after({"Retry-After": "2.5"}), 2.5)
        self.assertEqual(probe.parse_retry_after({"Retry-After": "-4"}), 0.0)
        self.assertIsNone(probe.parse_retry_after({"Retry-After": "not-a-date"}))

        future = datetime.now(timezone.utc) + timedelta(seconds=20)
        future_delay = probe.parse_retry_after(
            {"Retry-After": format_datetime(future, usegmt=True)}
        )
        self.assertIsNotNone(future_delay)
        self.assertGreater(future_delay, 0)
        self.assertLessEqual(future_delay, 20)

        past = datetime.now(timezone.utc) - timedelta(seconds=20)
        self.assertEqual(
            probe.parse_retry_after(
                {"Retry-After": format_datetime(past, usegmt=True)}
            ),
            0.0,
        )

    def test_retry_after_delay_is_honored_with_only_positive_jitter(self):
        with patch.object(probe.random, "uniform", return_value=0.1) as uniform:
            delay = probe.calculate_retry_delay(0, {"Retry-After": "2"})
        self.assertAlmostEqual(delay, 2.1)
        uniform.assert_called_once_with(0.0, 0.2)

    def test_retry_after_at_cap_is_allowed_but_above_cap_stops(self):
        with patch.object(probe.random, "uniform", return_value=0.0):
            self.assertEqual(
                probe.calculate_retry_delay(
                    0, {"Retry-After": str(probe.MAX_RETRY_DELAY_SECONDS)}
                ),
                probe.MAX_RETRY_DELAY_SECONDS,
            )
            self.assertIsNone(
                probe.calculate_retry_delay(
                    0, {"Retry-After": str(probe.MAX_RETRY_DELAY_SECONDS + 1)}
                )
            )

    def test_exponential_backoff_grows_and_is_capped(self):
        with patch.object(probe.random, "uniform", return_value=0.25) as uniform:
            first = probe.calculate_retry_delay(0, {})
            second = probe.calculate_retry_delay(1, {})
            capped = probe.calculate_retry_delay(10, {})
        self.assertEqual(first, 1.25)
        self.assertEqual(second, 2.25)
        self.assertEqual(capped, probe.MAX_RETRY_DELAY_SECONDS)
        self.assertEqual(uniform.call_count, 3)

    def test_all_configured_retryable_http_statuses_retry_once_then_succeed(self):
        for status in sorted(probe.RETRYABLE_HTTP_STATUSES):
            with self.subTest(status=status):
                exit_code, stdout, stderr, urlopen, sleep = self.run_probe(
                    [
                        make_http_error(status, headers={"Retry-After": "0"}),
                        FakeResponse(body=response_body()),
                    ],
                    args=("--max-retries", "2"),
                )
                self.assertEqual(exit_code, 0)
                self.assertEqual(urlopen.call_count, 2)
                self.assertEqual(sleep.call_count, 1)
                self.assertIn("RESULT: GENERATION_SUCCEEDED", stdout)
                self.assertIn("RETRIES_USED: 1", stdout)
                self.assertIn(f"RETRY: HTTP {status}", stderr)
                self.assertNotIn("test-key", stdout + stderr)

    def test_non_retryable_http_statuses_fail_fast(self):
        expected_results = {
            400: "REQUEST_OR_MODEL_COMPATIBILITY_ERROR",
            401: "API_KEY_AUTHENTICATION_ERROR",
            402: "BILLING_OR_PAYMENT_REQUIRED",
            403: "ACCESS_OR_PROJECT_ELIGIBILITY_ERROR",
            404: "MODEL_OR_ENDPOINT_NOT_FOUND",
            418: "REQUEST_FAILED",
            501: "REQUEST_FAILED",
        }
        for status, expected_result in expected_results.items():
            with self.subTest(status=status):
                exit_code, stdout, stderr, urlopen, sleep = self.run_probe(
                    [make_http_error(status)], args=("--max-retries", "3")
                )
                self.assertEqual(exit_code, 1)
                self.assertEqual(urlopen.call_count, 1)
                sleep.assert_not_called()
                self.assertIn(f"HTTP_STATUS: {status}", stdout)
                self.assertIn(f"RESULT: {expected_result}", stdout)
                self.assertNotIn("RETRY:", stderr)
                self.assertNotIn("test-key", stdout + stderr)

    def test_persistent_429_stops_after_configured_retry_budget_and_reports_quota(self):
        errors = [make_http_error(429, headers={"Retry-After": "0"}) for _ in range(3)]
        exit_code, stdout, stderr, urlopen, sleep = self.run_probe(
            errors, args=("--max-retries", "2")
        )
        self.assertEqual(exit_code, 1)
        self.assertEqual(urlopen.call_count, 3)  # initial request + 2 retries
        self.assertEqual(sleep.call_count, 2)
        self.assertIn("RESULT: QUOTA_OR_RATE_LIMIT_ERROR", stdout)
        self.assertIn("RETRIES_USED: 2", stdout)
        self.assertIn("ERROR_STATUS: RESOURCE_EXHAUSTED", stdout)
        self.assertIn("ERROR_DETAILS:", stdout)
        self.assertIn("quota/rate/spend limits", stdout)
        self.assertNotIn("test-key", stdout + stderr)

    def test_retry_after_over_cap_stops_without_retrying_early(self):
        exit_code, stdout, stderr, urlopen, sleep = self.run_probe(
            [make_http_error(429, headers={"Retry-After": "60"})],
            args=("--max-retries", "2"),
        )
        self.assertEqual(exit_code, 1)
        self.assertEqual(urlopen.call_count, 1)
        sleep.assert_not_called()
        self.assertIn("RETRY_STOP:", stderr)
        self.assertIn("RESULT: QUOTA_OR_RATE_LIMIT_ERROR", stdout)

    def test_success_reports_model_response_and_sends_expected_request(self):
        exit_code, stdout, stderr, urlopen, sleep = self.run_probe(
            [FakeResponse(body=response_body())],
            args=("--model", "gemini-3.6-flash"),
        )
        self.assertEqual(exit_code, 0)
        self.assertEqual(urlopen.call_count, 1)
        sleep.assert_not_called()
        self.assertIn("REQUESTED_MODEL_ID: gemini-3.6-flash", stdout)
        self.assertIn("MODEL_RESPONSE: QUOTA_TEST_OK", stdout)
        self.assertIn("MODEL_VERSION: gemini-test", stdout)
        self.assertIn("USAGE_METADATA:", stdout)
        self.assertNotIn("test-key", stdout + stderr)

        request = urlopen.call_args.args[0]
        self.assertTrue(
            request.full_url.endswith("/models/gemini-3.6-flash:generateContent")
        )
        self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["generationConfig"]["maxOutputTokens"], 16)
        self.assertEqual(
            payload["contents"][0]["parts"][0]["text"], probe.DEFAULT_PROMPT
        )

    def test_network_errors_retry_and_can_recover(self):
        exit_code, stdout, stderr, urlopen, sleep = self.run_probe(
            [
                urllib.error.URLError("offline"),
                TimeoutError("timed out"),
                FakeResponse(body=response_body()),
            ],
            args=("--max-retries", "2"),
        )
        self.assertEqual(exit_code, 0)
        self.assertEqual(urlopen.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertIn("RETRIES_USED: 2", stdout)
        self.assertIn("RESULT: GENERATION_SUCCEEDED", stdout)
        self.assertIn("RETRY: network error", stderr)

    def test_exhausted_network_retries_return_network_exit_code(self):
        exit_code, stdout, stderr, urlopen, sleep = self.run_probe(
            [urllib.error.URLError("offline"), urllib.error.URLError("still offline")],
            args=("--max-retries", "1"),
        )
        self.assertEqual(exit_code, 3)
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(sleep.call_count, 1)
        self.assertIn("RESULT: NETWORK_ERROR", stdout)
        self.assertIn("quota status is unknown", stdout)
        self.assertNotIn("HTTP_STATUS:", stdout)

    def test_network_failure_after_429_does_not_report_stale_http_status(self):
        exit_code, stdout, stderr, urlopen, sleep = self.run_probe(
            [
                make_http_error(429, headers={"Retry-After": "0"}),
                urllib.error.URLError("offline after throttling"),
            ],
            args=("--max-retries", "1"),
        )
        self.assertEqual(exit_code, 3)
        self.assertEqual(urlopen.call_count, 2)
        self.assertIn("RESULT: NETWORK_ERROR", stdout)
        self.assertNotIn("HTTP_STATUS: 429", stdout)

    def test_missing_api_key_fails_closed_without_network_call(self):
        exit_code, stdout, stderr, urlopen, sleep = self.run_probe(
            [], api_key=None
        )
        self.assertEqual(exit_code, 2)
        urlopen.assert_not_called()
        sleep.assert_not_called()
        self.assertIn("GEMINI_API_KEY is not set", stderr)
        self.assertNotIn("test-key", stdout + stderr)

    def test_retry_count_outside_supported_range_is_rejected_before_network(self):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            with patch.object(
                sys, "argv", ["gemini_quota_test.py", "--max-retries", "4"]
            ):
                with patch.object(probe.urllib.request, "urlopen") as urlopen:
                    with contextlib.redirect_stdout(stdout):
                        with contextlib.redirect_stderr(stderr):
                            with self.assertRaises(SystemExit) as raised:
                                probe.main()
        self.assertEqual(raised.exception.code, 2)
        urlopen.assert_not_called()
        self.assertIn("--max-retries must be between 0 and 3", stderr.getvalue())

    def test_read_limited_reports_truncation_and_parse_json_handles_invalid_body(self):
        exact_body = b"x" * probe.MAX_RESPONSE_BYTES
        body, truncated = probe.read_limited(io.BytesIO(exact_body))
        self.assertEqual(body, exact_body)
        self.assertFalse(truncated)

        oversized_body = b"y" * (probe.MAX_RESPONSE_BYTES + 5)
        body, truncated = probe.read_limited(io.BytesIO(oversized_body))
        self.assertEqual(len(body), probe.MAX_RESPONSE_BYTES)
        self.assertTrue(truncated)

        parsed, text = probe.parse_json_body(b'{"ok": true}')
        self.assertEqual(parsed, {"ok": True})
        self.assertEqual(text, "")
        parsed, text = probe.parse_json_body(b"not-json")
        self.assertEqual(parsed, {})
        self.assertEqual(text, "not-json")


if __name__ == "__main__":
    unittest.main()
