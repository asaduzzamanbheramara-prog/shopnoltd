import { access, copyFile, mkdir } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const portalRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const sourceRoot = resolve(portalRoot, '../shopnoltd-web/public');
const targetRoot = resolve(portalRoot, 'public');
const assets = [
  'software-os-center.html',
  'offline-recovery-guide.html',
  'catalogue.json',
];

await mkdir(targetRoot, { recursive: true });
for (const asset of assets) {
  const source = resolve(sourceRoot, asset);
  const target = resolve(targetRoot, asset);
  await access(source);
  await copyFile(source, target);
  process.stdout.write(`Copied shared static asset: ${asset}\n`);
}
