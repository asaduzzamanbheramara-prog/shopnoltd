const UPSTREAM = "https://social.shopnoltd.dpdns.org";
const BLOG_PREFIX = "/api/v2/blog";
const UPSTREAM_BLOG_PREFIX = "/api/v1/blog";

function methodNotAllowed() {
  return new Response("Method Not Allowed", {
    status: 405,
    headers: { Allow: "GET, HEAD", "Cache-Control": "no-store" },
  });
}

export async function onRequest(context) {
  const { request } = context;
  if (request.method !== "GET" && request.method !== "HEAD") {
    return methodNotAllowed();
  }

  const incoming = new URL(request.url);
  if (incoming.pathname !== BLOG_PREFIX && !incoming.pathname.startsWith(BLOG_PREFIX + "/")) {
    return new Response("Not Found", { status: 404 });
  }

  // The social-service's published-blog GET facade is public and read-only.
  // Forward only representation preferences; never forward credentials/cookies.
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
    return new Response(request.method === "HEAD" ? null : upstream.body, {
      status: upstream.status,
      statusText: upstream.statusText,
      headers: responseHeaders,
    });
  } catch {
    return new Response("Editorial API temporarily unavailable", {
      status: 502,
      headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
    });
  }
}
