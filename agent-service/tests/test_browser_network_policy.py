import os
import socket
import unittest
from unittest.mock import patch

os.environ.setdefault("LITELLM_MASTER_KEY", "ci-only-not-a-real-key")
os.environ.setdefault("WORKSPACE", "/tmp/shopno-agent-network-policy-tests")

import main


class PublicBrowserDestinationTests(unittest.TestCase):
    def test_public_ip_is_allowed(self):
        self.assertEqual(main.validate_public_http_url("https://8.8.8.8/"), "https://8.8.8.8/")

    def test_private_ip_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "private and non-global"):
            main.validate_public_http_url("http://10.0.0.8/")

    def test_local_hostname_is_rejected_without_dns(self):
        with self.assertRaisesRegex(ValueError, "private and local"):
            main.validate_public_http_url("http://localhost/")

    def test_hostname_resolving_to_private_address_is_rejected(self):
        answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 443))]
        with patch.object(main.socket, "getaddrinfo", return_value=answer):
            with self.assertRaisesRegex(ValueError, "private and non-global"):
                main.validate_public_http_url("https://example.test/")

    def test_hostname_resolving_to_public_address_is_allowed(self):
        answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with patch.object(main.socket, "getaddrinfo", return_value=answer):
            self.assertEqual(
                main.validate_public_http_url("https://example.test/"),
                "https://example.test/",
            )

    def test_mixed_public_and_private_dns_answers_are_rejected(self):
        answer = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443)),
        ]
        with patch.object(main.socket, "getaddrinfo", return_value=answer):
            with self.assertRaisesRegex(ValueError, "private and non-global"):
                main.validate_public_http_url("https://mixed.example.test/")

    def test_dns_failure_fails_closed(self):
        with patch.object(main.socket, "getaddrinfo", side_effect=socket.gaierror("no answer")):
            with self.assertRaisesRegex(ValueError, "could not be resolved"):
                main.validate_public_http_url("https://missing.example.test/")

    def test_embedded_credentials_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "without embedded credentials"):
            main.validate_public_http_url("https://user:pass@example.com/")


if __name__ == "__main__":
    unittest.main()
