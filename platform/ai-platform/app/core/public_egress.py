"""Connection-time DNS pinning for user-configured outbound HTTP destinations."""
import asyncio
import ipaddress
import socket

from aiohttp.abc import AbstractResolver


class PublicOnlyResolver(AbstractResolver):
    """Resolve once per connection and return only globally routable numeric IPs.

    aiohttp connects to the returned numeric address but retains the request URL's
    hostname for HTTP Host and TLS SNI/certificate verification. This closes the
    validate-then-resolve-again gap present when DNS is checked before an HTTP client
    performs its own independent lookup.
    """

    async def resolve(self, host, port=0, family=socket.AF_INET):
        hostname = host.rstrip(".").lower()
        if "%" in hostname:
            raise OSError("Scoped IP destinations are blocked")
        try:
            try:
                literal = ipaddress.ip_address(hostname)
                addresses = [literal]
            except ValueError:
                answers = await asyncio.wait_for(
                    asyncio.to_thread(
                        socket.getaddrinfo,
                        hostname,
                        port,
                        family,
                        socket.SOCK_STREAM,
                    ),
                    timeout=5,
                )
                addresses = [ipaddress.ip_address(answer[4][0]) for answer in answers]
        except (OSError, ValueError, asyncio.TimeoutError) as exc:
            raise OSError("Destination DNS could not be safely resolved") from exc

        normalized = set()
        for address in addresses:
            if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
                address = address.ipv4_mapped
            if isinstance(address, ipaddress.IPv6Address) and address in ipaddress.IPv6Network("64:ff9b::/96"):
                raise OSError("NAT64 translation destinations are blocked")
            if not address.is_global:
                raise OSError("Private and non-global IP destinations are blocked")
            normalized.add(address)
        if not normalized:
            raise OSError("Destination DNS returned no usable addresses")

        return [
            {
                "hostname": host,
                "host": str(address),
                "port": port,
                "family": socket.AF_INET6 if address.version == 6 else socket.AF_INET,
                "proto": socket.IPPROTO_TCP,
                "flags": socket.AI_NUMERICHOST,
            }
            for address in sorted(normalized, key=lambda item: (item.version, int(item)))
        ]

    async def close(self):
        return None
