const ORIGIN = "https://shopnoltd-keycloak-cloud.onrender.com";
const PUBLIC_HOST = "auth.shopnoltd.dpdns.org";

export default {
  async fetch(request) {
    const incoming = new URL(request.url);
    const upstream = new URL(ORIGIN);
    upstream.pathname = incoming.pathname;
    upstream.search = incoming.search;

    const headers = new Headers(request.headers);
    headers.set("X-Forwarded-Host", PUBLIC_HOST);
    headers.set("X-Forwarded-Proto", "https");
    headers.set("X-Forwarded-Port", "443");
    headers.delete("host");

    const init = {
      method: request.method,
      headers,
      redirect: "manual",
    };
    if (request.method !== "GET" && request.method !== "HEAD") {
      init.body = request.body;
    }

    try {
      const upstreamResponse = await fetch(new Request(upstream.toString(), init));
      const responseHeaders = new Headers(upstreamResponse.headers);
      responseHeaders.delete("server");
      responseHeaders.set("X-Shopnoltd-Auth-Proxy", "cloudflare-worker");
      return new Response(upstreamResponse.body, {
        status: upstreamResponse.status,
        statusText: upstreamResponse.statusText,
        headers: responseHeaders,
      });
    } catch {
      return new Response("Shopnoltd identity origin is temporarily unavailable.", {
        status: 503,
        headers: {
          "content-type": "text/plain; charset=utf-8",
          "cache-control": "no-store",
          "retry-after": "20",
        },
      });
    }
  },
};
