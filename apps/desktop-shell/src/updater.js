'use strict';

const UPDATE_FEED = Object.freeze({
  provider: 'github',
  owner: 'asaduzzamanbheramara-prog',
  repo: 'shopnoltd',
  releaseType: 'release',
});

function isSupportedUpdateTarget(platform, env = {}) {
  if (platform === 'win32') return true;
  return platform === 'linux' && typeof env.APPIMAGE === 'string' && env.APPIMAGE.length > 0;
}

function createDesktopUpdater({ app, autoUpdater, dialog, platform, env = process.env }) {
  const enabled = Boolean(app.isPackaged) && isSupportedUpdateTarget(platform, env);
  if (!enabled) {
    return {
      enabled: false,
      reason: !app.isPackaged ? 'development-build' : 'unsupported-package-format',
      async checkForUpdates() { return null; },
    };
  }

  autoUpdater.autoDownload = false;
  autoUpdater.autoInstallOnAppQuit = false;
  autoUpdater.allowPrerelease = false;
  autoUpdater.allowDowngrade = false;
  autoUpdater.disableWebInstaller = true;
  autoUpdater.setFeedURL(UPDATE_FEED);

  let checking = false;
  let downloading = false;

  autoUpdater.on('checking-for-update', () => { checking = true; });
  autoUpdater.on('update-not-available', async () => {
    checking = false;
    await dialog.showMessageBox({
      type: 'info', title: 'Shopnoltd is up to date',
      message: 'No stable desktop update is available.', buttons: ['OK'], defaultId: 0,
    });
  });
  autoUpdater.on('update-available', async () => {
    checking = false;
    if (downloading) return;
    const answer = await dialog.showMessageBox({
      type: 'info', title: 'Shopnoltd update available',
      message: 'A stable update is available.',
      detail: 'Download it now? Shopnoltd will not install or restart until you confirm again.',
      buttons: ['Download update', 'Later'], defaultId: 0, cancelId: 1, noLink: true,
    });
    if (answer.response !== 0) return;
    downloading = true;
    try {
      await autoUpdater.downloadUpdate();
    } catch {
      downloading = false;
      await dialog.showMessageBox({
        type: 'error', title: 'Update download failed',
        message: 'The update could not be downloaded. Your installed version was not changed.',
        buttons: ['OK'],
      });
    }
  });
  autoUpdater.on('update-downloaded', async () => {
    downloading = false;
    const answer = await dialog.showMessageBox({
      type: 'question', title: 'Update ready',
      message: 'The update has been downloaded and verified.',
      detail: 'Install and restart Shopnoltd now? Choose Later to keep working.',
      buttons: ['Install and restart', 'Later'], defaultId: 1, cancelId: 1, noLink: true,
    });
    if (answer.response === 0) autoUpdater.quitAndInstall(false, true);
  });
  autoUpdater.on('error', async () => {
    checking = false;
    downloading = false;
    await dialog.showMessageBox({
      type: 'error', title: 'Could not check for updates',
      message: 'Shopnoltd could not verify an update from the stable release channel. Your installed version was not changed.',
      buttons: ['OK'],
    });
  });

  return {
    enabled: true,
    async checkForUpdates() {
      if (checking || downloading) return null;
      checking = true;
      try {
        return await autoUpdater.checkForUpdates();
      } catch {
        checking = false;
        await dialog.showMessageBox({
          type: 'error', title: 'Could not check for updates',
          message: 'Shopnoltd could not reach the stable release channel. Your installed version was not changed.',
          buttons: ['OK'],
        });
        return null;
      }
    },
  };
}

module.exports = { createDesktopUpdater, isSupportedUpdateTarget };
