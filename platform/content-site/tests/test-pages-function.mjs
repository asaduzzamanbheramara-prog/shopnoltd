import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const source = await readFile(new URL("../functions/api/v2/blog/[[path]].js", import.meta.url), "utf8");
const { onRequest } = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
const indexSource = await readFile(new URL("../functions/api/v2/blog/index.js", import.meta.url), "utf8");
assert.ok(indexSource.includes('export { onRequest } from "./[[path]].js";'));

let calls = [];
globalThis.fetch = async (url, options) => {
  calls.push({ url: String(url), options });
  return new Response('{"items":[]}', {
    status: 200,
    headers: {
      "Content-Type": "application/json",
      "Set-Cookie": "session=secret; HttpOnly",
      "X-Upstream-Test": "present",
    },
  });
};

const getRequest = new Request("https://preview.example/api/v2/blog/hello?limit=5", {
  method: "GET",
  headers: {
    Accept: "application/json",
    "Accept-Language": "en-US",
    Origin: "https://content.shopnoltd.dpdns.org",
    Authorization: "Bearer must-not-forward",
    Cookie: "session=must-not-forward",
  },
});
const getResponse = await onRequest({ request: getRequest });
assert.equal(getResponse.status, 200);
assert.equal(await getResponse.text(), '{"items":[]}');
assert.equal(calls.length, 1);
assert.equal(calls[0].url, "https://social.shopnoltd.dpdns.org/api/v1/blog/hello?limit=5");
assert.equal(calls[0].options.method, "GET");
assert.equal(calls[0].options.headers.get("accept"), "application/json");
assert.equal(calls[0].options.headers.get("accept-language"), "en-US");
assert.equal(calls[0].options.headers.get("x-forwarded-proto"), "https");
assert.equal(calls[0].options.headers.has("authorization"), false);
assert.equal(calls[0].options.headers.has("cookie"), false);
assert.equal(getResponse.headers.has("set-cookie"), false);
assert.equal(getResponse.headers.get("x-content-type-options"), "nosniff");
assert.equal(getResponse.headers.get("access-control-allow-origin"), "https://content.shopnoltd.dpdns.org");

const listResponse = await onRequest({
  request: new Request("https://preview.example/api/v2/blog?category=General"),
});
assert.equal(listResponse.status, 200);
assert.equal(calls.length, 2);
assert.equal(calls[1].url, "https://social.shopnoltd.dpdns.org/api/v1/blog?category=General");

const postResponse = await onRequest({
  request: new Request("https://preview.example/api/v2/blog", { method: "POST" }),
});
assert.equal(postResponse.status, 405);
assert.equal(postResponse.headers.get("allow"), "GET, HEAD, OPTIONS");
assert.equal(calls.length, 2);

const optionsResponse = await onRequest({
  request: new Request("https://preview.example/api/v2/blog", {
    method: "OPTIONS",
    headers: {
      Origin: "https://content.shopnoltd.dpdns.org",
      "Access-Control-Request-Method": "GET",
      "Access-Control-Request-Headers": "accept",
    },
  }),
});
assert.equal(optionsResponse.status, 204);
assert.equal(optionsResponse.headers.get("access-control-allow-origin"), "https://content.shopnoltd.dpdns.org");
assert.equal(optionsResponse.headers.get("access-control-allow-methods"), "GET, HEAD, OPTIONS");
assert.equal(calls.length, 2);

const invalidPathResponse = await onRequest({
  request: new Request("https://preview.example/api/v2/blogger"),
});
assert.equal(invalidPathResponse.status, 404);
assert.equal(calls.length, 2);

const headResponse = await onRequest({
  request: new Request("https://preview.example/api/v2/blog", { method: "HEAD" }),
});
assert.equal(headResponse.status, 200);
assert.equal(headResponse.body, null);
assert.equal(calls.length, 3);
assert.equal(calls[2].url, "https://social.shopnoltd.dpdns.org/api/v1/blog");
assert.equal(calls[2].options.method, "HEAD");

globalThis.fetch = async () => { throw new Error("simulated upstream outage"); };
const failedResponse = await onRequest({
  request: new Request("https://preview.example/api/v2/blog"),
});
assert.equal(failedResponse.status, 502);
assert.match(await failedResponse.text(), /temporarily unavailable/);

console.log("Cloudflare Pages Function behavior tests passed");
