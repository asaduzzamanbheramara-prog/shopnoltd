import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const source = await readFile(new URL("../functions/api/v2/blog/[[path]].js", import.meta.url), "utf8");
const { onRequest } = await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
const indexSource = await readFile(new URL("../functions/api/v2/blog/index.js", import.meta.url), "utf8");
const indexModule = await import(`data:text/javascript;base64,${Buffer.from(indexSource).toString("base64")}`);
assert.equal(indexModule.onRequest, onRequest);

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
    Authorization: "Bearer must-not-forward",
    Cookie: "session=must-not-forward",
  },
});
const getResponse = await onRequest({ request: getRequest });
assert.equal(getResponse.status, 200);
assert.equal(await getResponse.text(), '{"items":[]}');
assert.equal(calls.length, 1);
assert.equal(calls[0].url, "https://api.shopnoltd.dpdns.org/api/v2/blog/hello?limit=5");
assert.equal(calls[0].options.method, "GET");
assert.equal(calls[0].options.headers.get("accept"), "application/json");
assert.equal(calls[0].options.headers.get("accept-language"), "en-US");
assert.equal(calls[0].options.headers.get("x-forwarded-proto"), "https");
assert.equal(calls[0].options.headers.has("authorization"), false);
assert.equal(calls[0].options.headers.has("cookie"), false);
assert.equal(getResponse.headers.has("set-cookie"), false);
assert.equal(getResponse.headers.get("x-content-type-options"), "nosniff");

const postResponse = await onRequest({
  request: new Request("https://preview.example/api/v2/blog", { method: "POST" }),
});
assert.equal(postResponse.status, 405);
assert.equal(postResponse.headers.get("allow"), "GET, HEAD");
assert.equal(calls.length, 1);

const invalidPathResponse = await onRequest({
  request: new Request("https://preview.example/api/v2/blogger"),
});
assert.equal(invalidPathResponse.status, 404);
assert.equal(calls.length, 1);

const headResponse = await onRequest({
  request: new Request("https://preview.example/api/v2/blog", { method: "HEAD" }),
});
assert.equal(headResponse.status, 200);
assert.equal(headResponse.body, null);
assert.equal(calls.length, 2);
assert.equal(calls[1].options.method, "HEAD");

globalThis.fetch = async () => { throw new Error("simulated upstream outage"); };
const failedResponse = await onRequest({
  request: new Request("https://preview.example/api/v2/blog"),
});
assert.equal(failedResponse.status, 502);
assert.match(await failedResponse.text(), /temporarily unavailable/);

console.log("Cloudflare Pages Function behavior tests passed");
