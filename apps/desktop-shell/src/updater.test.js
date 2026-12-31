'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const { createDesktopUpdater, isSupportedUpdateTarget } = require('./updater');

function fixture({ platform = 'win32', packaged = true, env = {} } = {}) {
  const autoUpdater = new EventEmitter();
  Object.assign(autoUpdater, {
    setFeedURL(value) { this.feed = value; },
    async checkForUpdates() { return { updateInfo: { version: '1.0.1' } }; },
    async downloadUpdate() { this.downloadCalls = (this.downloadCalls || 0) + 1; },
    quitAndInstall(...args) { this.installArgs = args; },
  });
  const dialogs = [];
  const dialog = { async showMessageBox(options) {
    dialogs.push(options);
    return { response: fixture.response ?? 1 };
  } };
  const app = { isPackaged: packaged };
  return { autoUpdater, dialog, app, dialogs, updater: createDesktopUpdater({ app, autoUpdater, dialog, platform, env }) };
}

test('only Windows and Linux AppImage packages are update-enabled', () => {
  assert.equal(isSupportedUpdateTarget('win32'), true);
  assert.equal(isSupportedUpdateTarget('linux', { APPIMAGE: '/opt/shopnoltd.AppImage' }), true);
  assert.equal(isSupportedUpdateTarget('linux', {}), false);
  assert.equal(isSupportedUpdateTarget('darwin'), false);
});
test('development and unsupported packages fail closed', () => {
  assert.equal(fixture({ packaged: false }).updater.enabled, false);
  assert.equal(fixture({ platform: 'linux' }).updater.enabled, false);
  assert.equal(fixture({ platform: 'darwin' }).updater.enabled, false);
});
test('stable GitHub feed and manual-only download are configured', () => {
  const f = fixture();
  assert.equal(f.updater.enabled, true);
  assert.deepEqual(f.autoUpdater.feed, { provider: 'github', owner: 'asaduzzamanbheramara-prog', repo: 'shopnoltd', releaseType: 'release' });
  assert.equal(f.autoUpdater.autoDownload, false);
  assert.equal(f.autoUpdater.autoInstallOnAppQuit, false);
  assert.equal(f.autoUpdater.allowPrerelease, false);
});
test('download and installation require separate user confirmations', async () => {
  const f = fixture();
  fixture.response = 0;
  f.autoUpdater.emit('update-available', { version: '1.0.1' });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(f.autoUpdater.downloadCalls, 1);
  fixture.response = 1;
  f.autoUpdater.emit('update-downloaded');
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(f.autoUpdater.installArgs, undefined);
  fixture.response = 0;
  f.autoUpdater.emit('update-downloaded');
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(f.autoUpdater.installArgs, [false, true]);
  fixture.response = 1;
});
