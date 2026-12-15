const API_ORIGIN = "https://api.shopnoltd.dpdns.org";
const API_PREFIX = "/api/v2/blog";

const SECURITY_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "X-Frame-Options": "DENY",
  "Content-Security-Policy": "default-src 'self'; script-src 'self' https://nap5k.com; connect-src 'self'; img-src 'self' https: data:; style-src 'self' 'unsafe-inline'; frame-src https://www.youtube-nocookie.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
};

const HOP_BY_HOP_HEADERS = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
]);

function isSafeSuffix(suffix) {
  if (!suffix) return true;
  return suffix.split("/").every((segment) => {
    if (!segment) return true;
    try {
      const decoded = decodeURIComponent(segment);
      return decoded !== "." && decoded !== ".." &&
        !decoded.includes("/") && !decoded.includes("\\") &&
        !/%[0-9a-f]{2}/i.test(decoded) &&
        ![...decoded].some((char) => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127);
    } catch {
      return false;
    }
  });
}

function responseHeaders(upstreamHeaders, publicOrigin) {
  const headers = new Headers();
  for (const [name, value] of upstreamHeaders) {
    const lower = name.toLowerCase();
    if (lower === "set-cookie" || HOP_BY_HOP_HEADERS.has(lower)) continue;
    if (lower === "location") {
      try {
        const location = new URL(value, API_ORIGIN);
        if (location.origin === API_ORIGIN) {
          location.host = new URL(publicOrigin).host;
          headers.set(name, location.toString());
          continue;
        }
      } catch {
        // Preserve an upstream Location value that is not a valid URL.
      }
    }
    headers.set(name, value);
  }
  for (const [name, value] of Object.entries(SECURITY_HEADERS)) {
    headers.set(name, value);
  }
  return headers;
}

export async function onRequest({ request }) {
  if (request.method !== "GET" && request.method !== "HEAD") {
    return new Response("Method Not Allowed", {
      status: 405,
      headers: { Allow: "GET, HEAD", ...SECURITY_HEADERS },
    });
  }

  const incoming = new URL(request.url);
  if (!incoming.pathname.startsWith(API_PREFIX)) {
    return new Response("Not Found", { status: 404, headers: SECURITY_HEADERS });
  }

  const suffix = incoming.pathname.slice(API_PREFIX.length);
  if ((suffix && !suffix.startsWith("/")) || !isSafeSuffix(suffix)) {
    return new Response("Bad Request", { status: 400, headers: SECURITY_HEADERS });
  }

  const upstream = new URL(API_PREFIX + suffix, API_ORIGIN);
  upstream.search = incoming.search;

  const headers = new Headers();
  for (const name of ["accept", "accept-language", "if-none-match", "if-modified-since"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  try {
    const result = await fetch(upstream, {
      method: request.method,
      headers,
      redirect: "manual",
    });
    return new Response(request.method === "HEAD" ? null : result.body, {
      status: result.status,
      statusText: result.statusText,
      headers: responseHeaders(result.headers, incoming.origin),
    });
  } catch {
    return new Response("Editorial API temporarily unavailable.", {
      status: 502,
      headers: {
        "Content-Type": "text/plain; charset=utf-8",
        "Cache-Control": "no-store",
        ...SECURITY_HEADERS,
      },
    });
  }
}
