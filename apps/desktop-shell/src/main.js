const { app, BrowserWindow, shell, Menu, dialog } = require('electron');
const { autoUpdater } = require('electron-updater');
const path = require('path');
const { isTrustedPortalUrl, isSafeExternalUrl } = require('./navigation-policy');
const { createDesktopUpdater } = require('./updater');

const config = require(path.join(__dirname, 'configs', 'active.json'));
const DESKTOP_RELEASES_URL = 'https://github.com/asaduzzamanbheramara-prog/shopnoltd/releases';
let mainWindow;
let updater;

function openSafeExternalUrl(url) {
  if (isSafeExternalUrl(url, config.url)) void shell.openExternal(url).catch(() => {});
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280, height: 800,
    icon: path.join(__dirname, '..', 'build', 'icon.png'),
    title: config.title,
    webPreferences: {
      nodeIntegration: false, contextIsolation: true, sandbox: true,
      preload: path.join(__dirname, 'preload.js'),
    },
  });
  mainWindow.loadURL(config.url);
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (isTrustedPortalUrl(url, config.url)) return { action: 'allow' };
    openSafeExternalUrl(url);
    return { action: 'deny' };
  });
  mainWindow.webContents.on('will-navigate', (event, url) => {
    if (!isTrustedPortalUrl(url, config.url)) {
      event.preventDefault();
      openSafeExternalUrl(url);
    }
  });
  Menu.setApplicationMenu(buildMenu());
}

function buildMenu() {
  return Menu.buildFromTemplate([{
    label: config.title,
    submenu: [
      { label: 'Check for updates…', click: () => { void updater?.checkForUpdates(); } },
      { label: 'Get latest desktop installer', click: () => openSafeExternalUrl(DESKTOP_RELEASES_URL) },
      { type: 'separator' },
      { label: 'Reload', accelerator: 'CmdOrCtrl+R', click: () => mainWindow?.reload() },
      { label: 'Toggle DevTools', accelerator: 'CmdOrCtrl+Shift+I', click: () => mainWindow?.webContents.toggleDevTools() },
      { type: 'separator' }, { role: 'quit' },
    ],
  }]);
}

app.whenReady().then(() => {
  updater = createDesktopUpdater({ app, autoUpdater, dialog, platform: process.platform, env: process.env });
  createWindow();
});
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
