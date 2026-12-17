import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';

const worker = await readFile(new URL('../public/agent-code-runner.worker.js', import.meta.url), 'utf8');
const headers = await readFile(new URL('../public/_headers', import.meta.url), 'utf8');
const workspace = await readFile(new URL('../src/pages/AgentWorkspace.jsx', import.meta.url), 'utf8');

test('runner executes in a disposable Worker, not the UI event loop', () => {
  assert.match(workspace, /new Worker\(new URL\('\/agent-code-runner\.worker\.js'/);
  assert.match(workspace, /worker\.terminate\(\)/);
  assert.match(workspace, /2_000|2000/);
  assert.doesNotMatch(workspace, /new Worker\(URL\.createObjectURL/);
});

test('worker input and output are bounded', () => {
  assert.match(worker, /MAX_SOURCE = 12000/);
  assert.match(worker, /MAX_OUTPUT = 8000/);
  assert.match(worker, /source\.slice\(0, MAX_SOURCE\)/);
  assert.match(worker, /output\.join\("\\n"\)\.slice\(0, MAX_OUTPUT\)/);
});

test('worker response CSP denies network and nested workers', () => {
  assert.match(headers, /\/agent-code-runner\.worker\.js/);
  assert.match(headers, /script-src 'unsafe-eval'/);
  assert.match(headers, /connect-src 'none'/);
  assert.match(headers, /worker-src 'none'/);
  assert.match(headers, /X-Content-Type-Options: nosniff/);
});
