import test from "node:test";
import assert from "node:assert/strict";
import { onRequest } from "../functions/api/v2/blog/[[path]].js";

const originalFetch = globalThis.fetch;

test("GET proxies only the public editorial route and strips credentials/cookies", async () => {
  let observed;
  globalThis.fetch = async (url, init) => {
    observed = { url: String(url), init };
    return new Response('{"items":[]}', {
      status: 200,
      headers: {
        "Content-Type": "application/json",
        "Set-Cookie": "session=secret; HttpOnly",
        "ETag": '"editorial-v1"',
      },
    });
  };
  try {
    const request = new Request("https://content.shopnoltd.dpdns.org/api/v2/blog/post-1?lang=en", {
      headers: {
        Authorization: "Bearer must-not-forward",
        Cookie: "session=must-not-forward",
        Accept: "application/json",
        "Accept-Language": "en",
      },
    });
    const response = await onRequest({ request });
    assert.equal(response.status, 200);
    assert.equal(observed.url, "https://api.shopnoltd.dpdns.org/api/v2/blog/post-1?lang=en");
    assert.equal(observed.init.method, "GET");
    assert.equal(observed.init.headers.get("authorization"), null);
    assert.equal(observed.init.headers.get("cookie"), null);
    assert.equal(observed.init.headers.get("accept"), "application/json");
    assert.equal(response.headers.get("set-cookie"), null);
    assert.equal(response.headers.get("x-frame-options"), "DENY");
    assert.match(response.headers.get("content-security-policy"), /frame-ancestors 'none'/);
    assert.deepEqual(await response.json(), { items: [] });
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("HEAD preserves upstream status and does not return a body", async () => {
  let observedMethod;
  globalThis.fetch = async (_url, init) => {
    observedMethod = init.method;
    return new Response(null, { status: 304, headers: { ETag: '"v1"' } });
  };
  try {
    const response = await onRequest({
      request: new Request("https://content.shopnoltd.dpdns.org/api/v2/blog", { method: "HEAD" }),
    });
    assert.equal(observedMethod, "HEAD");
    assert.equal(response.status, 304);
    assert.equal(await response.text(), "");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("write methods are rejected without contacting the upstream", async () => {
  let called = false;
  globalThis.fetch = async () => { called = true; throw new Error("must not be called"); };
  try {
    const response = await onRequest({
      request: new Request("https://content.shopnoltd.dpdns.org/api/v2/blog", { method: "POST" }),
    });
    assert.equal(response.status, 405);
    assert.equal(response.headers.get("allow"), "GET, HEAD");
    assert.equal(called, false);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("upstream failure returns a generic non-cacheable 502", async () => {
  globalThis.fetch = async () => { throw new Error("private upstream detail"); };
  try {
    const response = await onRequest({
      request: new Request("https://content.shopnoltd.dpdns.org/api/v2/blog"),
    });
    assert.equal(response.status, 502);
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.doesNotMatch(await response.text(), /private upstream detail/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("same-origin upstream redirects remain on the public content host", async () => {
  globalThis.fetch = async () => new Response(null, {
    status: 302,
    headers: { Location: "https://api.shopnoltd.dpdns.org/api/v2/blog/canonical-post" },
  });
  try {
    const response = await onRequest({
      request: new Request("https://content.shopnoltd.dpdns.org/api/v2/blog/old-post"),
    });
    assert.equal(response.status, 302);
    assert.equal(
      response.headers.get("location"),
      "https://content.shopnoltd.dpdns.org/api/v2/blog/canonical-post",
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});


test("encoded path separators and malformed escapes are rejected before proxying", async () => {
  let called = false;
  globalThis.fetch = async () => { called = true; throw new Error("must not be called"); };
  try {
    for (const suffix of ["/%2Fadmin", "/%5Cadmin", "/%252Fadmin", "/%252e%252e/private", "/%ZZ"]) {
      const response = await onRequest({
        request: new Request("https://content.shopnoltd.dpdns.org/api/v2/blog" + suffix),
      });
      assert.equal(response.status, 400, suffix);
    }
    assert.equal(called, false);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("external upstream redirects are not rewritten to the public content host", async () => {
  globalThis.fetch = async () => new Response(null, {
    status: 302,
    headers: { Location: "https://login.example.net/continue" },
  });
  try {
    const response = await onRequest({
      request: new Request("https://content.shopnoltd.dpdns.org/api/v2/blog/private"),
    });
    assert.equal(response.status, 302);
    assert.equal(response.headers.get("location"), "https://login.example.net/continue");
  } finally {
    globalThis.fetch = originalFetch;
  }
});
