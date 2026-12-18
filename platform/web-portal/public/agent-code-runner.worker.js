const MAX_SOURCE = 12000;
const MAX_OUTPUT = 8000;

function printable(value) {
  if (typeof value === "string") return value;
  try { return JSON.stringify(value) ?? String(value); }
  catch { return String(value); }
}

self.addEventListener("message", async (event) => {
  const source = typeof event.data?.source === "string" ? event.data.source.slice(0, MAX_SOURCE) : "";
  const output = [];
  let outputLength = 0;

  const write = (...values) => {
    if (outputLength >= MAX_OUTPUT) return;
    const line = values.map(printable).join(" ");
    const clipped = line.slice(0, MAX_OUTPUT - outputLength);
    output.push(clipped);
    outputLength += clipped.length + 1;
  };

  for (const level of ["log", "info", "warn", "error", "debug"]) {
    console[level] = (...values) => write(...values);
  }

  try {
    // Dynamic execution is permitted only inside this disposable worker.
    // The worker response CSP blocks all network connections and nested workers.
    const execute = new Function('"use strict"; return (async () => {\n' + source + '\n})();');
    await execute();
  } catch (error) {
    write(error?.stack || error?.message || String(error));
  } finally {
    self.postMessage({
      type: "shopno-code-runner-result",
      output: output.join("\n").slice(0, MAX_OUTPUT) || "Code finished with no console output."
    });
    self.close();
  }
}, { once: true });
