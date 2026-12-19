const UPSTREAM = "https://social.shopnoltd.dpdns.org";
const BLOG_PREFIX = "/api/v2/blog";
const UPSTREAM_BLOG_PREFIX = "/api/v1/blog";
const ALLOWED_ORIGIN = "https://content.shopnoltd.dpdns.org";

function corsHeaders(origin) {
  const headers = new Headers();
  if (origin === ALLOWED_ORIGIN) {
    headers.set("Access-Control-Allow-Origin", ALLOWED_ORIGIN);
    headers.set("Vary", "Origin");
  }
  return headers;
}

function methodNotAllowed(origin) {
  const headers = corsHeaders(origin);
  headers.set("Allow", "GET, HEAD, OPTIONS");
  headers.set("Cache-Control", "no-store");
  return new Response("Method Not Allowed", { status: 405, headers });
}

export async function onRequest(context) {
  const { request } = context;
  const incoming = new URL(request.url);
  const origin = request.headers.get("Origin") || "";
  if (incoming.pathname !== BLOG_PREFIX && !incoming.pathname.startsWith(BLOG_PREFIX + "/")) {
    return new Response("Not Found", { status: 404 });
  }

  if (request.method === "OPTIONS") {
    if (origin !== ALLOWED_ORIGIN) return new Response("Forbidden", { status: 403 });
    const headers = corsHeaders(origin);
    headers.set("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS");
    headers.set("Access-Control-Allow-Headers", "Accept");
    headers.set("Access-Control-Max-Age", "600");
    headers.set("Cache-Control", "no-store");
    return new Response(null, { status: 204, headers });
  }
  if (request.method !== "GET" && request.method !== "HEAD") {
    return methodNotAllowed(origin);
  }

  // Public, read-only published-blog facade. Never forward credentials/cookies.
  const headers = new Headers({ "X-Forwarded-Proto": "https" });
  for (const name of ["accept", "accept-language"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  const upstreamUrl = new URL(UPSTREAM);
  upstreamUrl.pathname = UPSTREAM_BLOG_PREFIX + incoming.pathname.slice(BLOG_PREFIX.length);
  upstreamUrl.search = incoming.search;

  try {
    const upstream = await fetch(upstreamUrl.toString(), {
      method: request.method,
      headers,
      redirect: "manual",
    });
    const responseHeaders = new Headers(upstream.headers);
    responseHeaders.delete("set-cookie");
    responseHeaders.delete("set-cookie2");
    responseHeaders.set("X-Content-Type-Options", "nosniff");
    for (const [name, value] of corsHeaders(origin)) responseHeaders.set(name, value);
    return new Response(request.method === "HEAD" ? null : upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: responseHeaders,
    });
  } catch {
    const responseHeaders = corsHeaders(origin);
    responseHeaders.set("Content-Type", "text/plain; charset=utf-8");
    responseHeaders.set("Cache-Control", "no-store");
    return new Response("Editorial API temporarily unavailable", { status: 502, headers: responseHeaders });
  }
}
