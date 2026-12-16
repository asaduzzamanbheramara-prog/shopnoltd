import asyncio
import socket
import unittest
from unittest import mock

from app.core.public_egress import PublicOnlyResolver


def answer(ip):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    sockaddr = (ip, 443, 0, 0) if family == socket.AF_INET6 else (ip, 443)
    return (family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr)


class PublicOnlyResolverTests(unittest.IsolatedAsyncioTestCase):
    async def test_pins_public_ipv4_answer_as_numeric_address(self):
        resolver = PublicOnlyResolver()
        with mock.patch("app.core.public_egress.socket.getaddrinfo", return_value=[answer("93.184.216.34")]):
            result = await resolver.resolve("public.example", 443, socket.AF_UNSPEC)
        self.assertEqual([entry["host"] for entry in result], ["93.184.216.34"])
        self.assertEqual(result[0]["hostname"], "public.example")
        self.assertEqual(result[0]["flags"], socket.AI_NUMERICHOST)

    async def test_rejects_mixed_public_and_private_answers(self):
        resolver = PublicOnlyResolver()
        with mock.patch(
            "app.core.public_egress.socket.getaddrinfo",
            return_value=[answer("93.184.216.34"), answer("10.0.0.8")],
        ):
            with self.assertRaisesRegex(OSError, "non-global"):
                await resolver.resolve("mixed.example", 443, socket.AF_UNSPEC)

    async def test_rejects_ipv6_unique_local_answer(self):
        resolver = PublicOnlyResolver()
        with mock.patch("app.core.public_egress.socket.getaddrinfo", return_value=[answer("fd00::8")]):
            with self.assertRaisesRegex(OSError, "non-global"):
                await resolver.resolve("private-v6.example", 443, socket.AF_UNSPEC)

    async def test_rejects_ipv4_mapped_private_ipv6(self):
        resolver = PublicOnlyResolver()
        with mock.patch(
            "app.core.public_egress.socket.getaddrinfo",
            return_value=[answer("::ffff:10.0.0.8")],
        ):
            with self.assertRaisesRegex(OSError, "non-global"):
                await resolver.resolve("mapped.example", 443, socket.AF_UNSPEC)

    async def test_rejects_well_known_nat64_translation_range(self):
        resolver = PublicOnlyResolver()
        with mock.patch(
            "app.core.public_egress.socket.getaddrinfo",
            return_value=[answer("64:ff9b::a00:1")],
        ):
            with self.assertRaisesRegex(OSError, "NAT64"):
                await resolver.resolve("nat64.example", 443, socket.AF_UNSPEC)

    async def test_rejects_loopback_literal_without_dns(self):
        resolver = PublicOnlyResolver()
        with mock.patch("app.core.public_egress.socket.getaddrinfo") as getaddrinfo:
            with self.assertRaisesRegex(OSError, "non-global"):
                await resolver.resolve("127.0.0.1", 443, socket.AF_UNSPEC)
        getaddrinfo.assert_not_called()

    async def test_fails_closed_on_dns_error(self):
        resolver = PublicOnlyResolver()
        with mock.patch(
            "app.core.public_egress.socket.getaddrinfo",
            side_effect=socket.gaierror("temporary failure"),
        ):
            with self.assertRaisesRegex(OSError, "DNS could not be safely resolved"):
                await resolver.resolve("missing.example", 443, socket.AF_UNSPEC)

    async def test_fails_closed_on_dns_timeout(self):
        resolver = PublicOnlyResolver()
        async def timeout(*args, **kwargs):
            raise asyncio.TimeoutError()
        with mock.patch("app.core.public_egress.asyncio.to_thread", side_effect=timeout):
            with self.assertRaisesRegex(OSError, "DNS could not be safely resolved"):
                await resolver.resolve("slow.example", 443, socket.AF_UNSPEC)


if __name__ == "__main__":
    unittest.main()
