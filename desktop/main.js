'use strict';

const {
  app,
  BrowserWindow,
  Menu,
  dialog,
  ipcMain,
  safeStorage,
  shell,
} = require('electron');
const { autoUpdater } = require('electron-updater');
const { spawn, spawnSync } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const net = require('net');
const path = require('path');

const APP_NAME = 'chess-coach';
app.setName(APP_NAME);

const REPO_ROOT = path.resolve(__dirname, '..');
const USER_DATA = path.join(app.getPath('appData'), APP_NAME);
app.setPath('userData', USER_DATA);

const DIRS = {
  root: USER_DATA,
  database: path.join(USER_DATA, 'database'),
  knowledge: path.join(USER_DATA, 'knowledge'),
  games: path.join(USER_DATA, 'games'),
  logs: path.join(USER_DATA, 'logs'),
  models: path.join(USER_DATA, 'models'),
  data: path.join(USER_DATA, 'data'),
  engine: path.join(USER_DATA, 'engine'),
};

let mainWindow = null;
let backendProc = null;
let backendInfo = null;
let backendExited = false;
let quitting = false;
let startingBackend = false;

function resourceRoot() {
  return app.isPackaged ? process.resourcesPath : REPO_ROOT;
}

function log(line) {
  try {
    fs.mkdirSync(DIRS.logs, { recursive: true });
    fs.appendFileSync(
      path.join(DIRS.logs, 'desktop.log'),
      `[${new Date().toISOString()}] ${line}\n`
    );
  } catch (_) {
    /* logging must never crash the app */
  }
}

function ensureDirs() {
  for (const dir of Object.values(DIRS)) {
    try {
      fs.mkdirSync(dir, { recursive: true });
    } catch (error) {
      log(`mkdir failed ${dir}: ${error && error.stack}`);
    }
  }
}

/* ------------------------------------------------------------------ */
/* Resource seeding (only fills missing files; never overwrites user data) */
/* ------------------------------------------------------------------ */

function copyFileIfMissing(source, target, mode) {
  if (!fs.existsSync(source) || fs.existsSync(target)) return false;
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.copyFileSync(source, target);
  if (mode) {
    try {
      fs.chmodSync(target, mode);
    } catch (_) {
      /* best effort */
    }
  }
  return true;
}

function seedModels() {
  const seed = path.join(resourceRoot(), 'models', 'fenshot', 'current');
  const target = path.join(DIRS.models, 'fenshot', 'current');
  if (!fs.existsSync(path.join(seed, 'manifest.json'))) return;
  if (fs.existsSync(path.join(target, 'manifest.json'))) return;
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.cpSync(seed, target, { recursive: true });
  log(`seeded model -> ${target}`);
}

function seedEngine() {
  const seed = app.isPackaged
    ? path.join(resourceRoot(), 'engine')
    : path.join(REPO_ROOT, 'desktop-resources', 'engine');
  if (!fs.existsSync(seed)) return;
  fs.mkdirSync(DIRS.engine, { recursive: true });
  for (const name of fs.readdirSync(seed)) {
    const source = path.join(seed, name);
    if (!fs.statSync(source).isFile()) continue;
    copyFileIfMissing(
      source,
      path.join(DIRS.engine, name),
      process.platform === 'win32' ? 0 : 0o755
    );
  }
}

function seedKnowledge() {
  const seed = app.isPackaged
    ? path.join(resourceRoot(), 'knowledge')
    : path.join(REPO_ROOT, 'desktop-resources', 'knowledge');
  if (!fs.existsSync(seed)) return;
  fs.mkdirSync(DIRS.knowledge, { recursive: true });
  for (const name of fs.readdirSync(seed)) {
    if (name.startsWith('.')) continue;
    const source = path.join(seed, name);
    if (fs.statSync(source).isFile()) {
      copyFileIfMissing(source, path.join(DIRS.knowledge, name));
    }
  }
}

function seedDatabase() {
  const seed = app.isPackaged
    ? path.join(resourceRoot(), 'seed', 'chess_coach.db')
    : path.join(REPO_ROOT, 'desktop-resources', 'seed', 'chess_coach.db');
  const target = path.join(DIRS.database, 'chess_coach.db');
  if (!fs.existsSync(seed) || fs.existsSync(target)) return;
  fs.copyFileSync(seed, target);
  log(`seeded database -> ${target}`);
}

function seedResources() {
  try {
    seedModels();
    seedEngine();
    seedKnowledge();
    seedDatabase();
  } catch (error) {
    log(`seed failure: ${error && error.stack}`);
  }
}

/* ------------------------------------------------------------------ */
/* Secrets: Electron safeStorage (Windows DPAPI / macOS Keychain)      */
/* ------------------------------------------------------------------ */

function secretsFile() {
  return path.join(USER_DATA, 'secrets.bin');
}

function loadSecrets() {
  try {
    if (!fs.existsSync(secretsFile())) return {};
    if (!safeStorage.isEncryptionAvailable()) return {};
    const decrypted = safeStorage.decryptString(fs.readFileSync(secretsFile()));
    return JSON.parse(decrypted || '{}');
  } catch (error) {
    log(`load secrets failed: ${error && error.message}`);
    return {};
  }
}

function writeSecrets(merged) {
  if (!safeStorage.isEncryptionAvailable()) {
    throw new Error('当前系统安全存储不可用，无法加密保存 API Key');
  }
  fs.mkdirSync(USER_DATA, { recursive: true });
  fs.writeFileSync(
    secretsFile(),
    safeStorage.encryptString(JSON.stringify(merged)),
    { mode: 0o600 }
  );
}

async function storeSecrets(patch) {
  const clean = {};
  for (const key of ['api_key', 'brave_key']) {
    if (patch && typeof patch[key] === 'string' && patch[key].trim()) {
      clean[key] = patch[key].trim();
    }
  }
  if (!Object.keys(clean).length) return { ok: true };
  const merged = { ...loadSecrets(), ...clean };
  writeSecrets(merged);
  if (backendInfo) {
    try {
      await backendRequest('POST', '/api/desktop/secrets', clean, 15000);
    } catch (error) {
      log(`push secrets to backend failed: ${error && error.message}`);
    }
  }
  return { ok: true, has_api_key: Boolean(merged.api_key), has_brave_key: Boolean(merged.brave_key) };
}

/* ------------------------------------------------------------------ */
/* Backend process                                                     */
/* ------------------------------------------------------------------ */

function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.unref();
    server.on('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

function findDevPython() {
  const candidates = [
    process.env.CHESS_COACH_PYTHON,
    path.join(REPO_ROOT, 'sdk-demo', '.venv', 'Scripts', 'python.exe'),
    path.join(REPO_ROOT, 'sdk-demo', '.venv', 'bin', 'python'),
    path.join(REPO_ROOT, '.venv', 'Scripts', 'python.exe'),
    path.join(REPO_ROOT, '.venv', 'bin', 'python'),
  ].filter(Boolean);
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) return candidate;
  }
  return process.platform === 'win32' ? 'python' : 'python3';
}

function buildBackendEnv(port, token) {
  const secrets = loadSecrets();
  const env = { ...process.env };
  delete env.CHESS_COACH_API_KEY;
  delete env.CHESS_COACH_BRAVE_KEY;
  Object.assign(env, {
    CHESS_COACH_DESKTOP: '1',
    CHESS_COACH_HOST: '127.0.0.1',
    CHESS_COACH_PORT: String(port),
    CHESS_COACH_TOKEN: token,
    CHESS_COACH_HOME: DIRS.root,
    CHESS_COACH_DATA_DIR: DIRS.data,
    CHESS_COACH_DB_PATH: path.join(DIRS.database, 'chess_coach.db'),
    CHESS_COACH_KNOWLEDGE_DIR: DIRS.knowledge,
    CHESS_COACH_TUTORIAL_INDEX: path.join(DIRS.knowledge, 'tutorial-index-v1.sqlite3'),
    CHESS_COACH_MODELS_DIR: DIRS.models,
    CHESS_COACH_BUNDLED_MODELS_DIR: path.join(resourceRoot(), 'models'),
    CHESS_COACH_LOG_DIR: DIRS.logs,
    CHESS_COACH_ENGINE_DIR: DIRS.engine,
    CHESS_COACH_VERSION: app.getVersion(),
    PYTHONIOENCODING: 'utf-8',
    PYTHONUTF8: '1',
  });
  if (secrets.api_key) env.CHESS_COACH_API_KEY = secrets.api_key;
  if (secrets.brave_key) env.CHESS_COACH_BRAVE_KEY = secrets.brave_key;
  return env;
}

async function startBackend() {
  if (startingBackend) throw new Error('后端正在启动');
  startingBackend = true;
  try {
    const port = await freePort();
    const token = crypto.randomBytes(32).toString('hex');
    let command;
    let args;
    let cwd;
    if (app.isPackaged) {
      command = path.join(
        process.resourcesPath,
        'backend',
        process.platform === 'win32' ? 'chess-coach-backend.exe' : 'chess-coach-backend'
      );
      args = [];
      cwd = process.resourcesPath;
    } else {
      command = findDevPython();
      args = [path.join(REPO_ROOT, 'desktop', 'backend_entry.py')];
      cwd = REPO_ROOT;
    }
    const logFile = path.join(DIRS.logs, 'backend.log');
    const logStream = fs.createWriteStream(logFile, { flags: 'a' });
    backendExited = false;
    backendProc = spawn(command, args, {
      cwd,
      env: buildBackendEnv(port, token),
      windowsHide: true,
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    backendProc.stdout.on('data', (chunk) => logStream.write(chunk));
    backendProc.stderr.on('data', (chunk) => logStream.write(chunk));
    backendProc.on('error', (error) => {
      backendExited = true;
      logStream.write(`\n[spawn error] ${error && error.stack}\n`);
      log(`backend spawn error: ${error && error.message}`);
    });
    backendProc.on('exit', (code, signal) => {
      backendExited = true;
      backendProc = null;
      logStream.write(`\n[backend exited] code=${code} signal=${signal}\n`);
      log(`backend exited code=${code} signal=${signal}`);
      if (!quitting) handleBackendCrash(code, signal);
    });
    backendInfo = { port, token };
    const deadline = Date.now() + 45000;
    while (Date.now() < deadline) {
      if (backendExited) {
        throw new Error(`后端启动失败，请查看日志：${logFile}`);
      }
      try {
        const response = await fetch(`http://127.0.0.1:${port}/health`, {
          signal: AbortSignal.timeout(1200),
        });
        if (response.ok) {
          log(`backend ready on 127.0.0.1:${port}`);
          return;
        }
      } catch (_) {
        /* keep polling */
      }
      await new Promise((resolve) => setTimeout(resolve, 300));
    }
    throw new Error(`后端启动超时，请查看日志：${logFile}`);
  } finally {
    startingBackend = false;
  }
}

function stopBackend() {
  const proc = backendProc;
  backendProc = null;
  if (!proc) return;
  try {
    proc.kill();
  } catch (_) {
    /* ignore */
  }
  if (process.platform === 'win32' && proc.pid) {
    try {
      spawnSync('taskkill', ['/pid', String(proc.pid), '/T', '/F'], {
        windowsHide: true,
        stdio: 'ignore',
        timeout: 4000,
      });
    } catch (_) {
      /* ignore */
    }
  }
}

async function handleBackendCrash(code, signal) {
  if (quitting || !mainWindow || mainWindow.isDestroyed()) return;
  log(`handling backend crash code=${code} signal=${signal}`);
  const { response } = await dialog.showMessageBox(mainWindow, {
    type: 'error',
    title: 'Chess Coach',
    message: '本地后端服务意外退出',
    detail: `退出码 ${code}${signal ? `，信号 ${signal}` : ''}。\n日志：${path.join(DIRS.logs, 'backend.log')}`,
    buttons: ['重启服务', '退出'],
    defaultId: 0,
    cancelId: 1,
  });
  if (response === 1) {
    app.quit();
    return;
  }
  try {
    await startBackend();
    loadMainPage();
  } catch (error) {
    dialog.showErrorBox('无法重启服务', String((error && error.message) || error));
    app.quit();
  }
}

function loadMainPage() {
  if (!mainWindow || !backendInfo) return;
  mainWindow.loadURL(
    `http://127.0.0.1:${backendInfo.port}/?token=${encodeURIComponent(backendInfo.token)}`
  );
}

async function backendRequest(method, route, body, timeoutMs = 30000) {
  if (!backendInfo) throw new Error('后端尚未启动');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`http://127.0.0.1:${backendInfo.port}${route}`, {
      method,
      headers: {
        'content-type': 'application/json',
        'x-chess-coach-token': backendInfo.token,
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
    const text = await response.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch (_) {
      data = { detail: text };
    }
    if (!response.ok) {
      throw new Error(data.detail || `HTTP ${response.status}`);
    }
    return data;
  } catch (error) {
    if (error && error.name === 'AbortError') throw new Error('请求超时');
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

/* ------------------------------------------------------------------ */
/* Window                                                              */
/* ------------------------------------------------------------------ */

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 920,
    minWidth: 1024,
    minHeight: 700,
    show: false,
    backgroundColor: '#14161a',
    title: 'Chess Coach',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
    },
  });
  const origin = `http://127.0.0.1:${backendInfo.port}`;
  mainWindow.once('ready-to-show', () => mainWindow.show());
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) {
      shell.openExternal(url).catch(() => {});
    }
    return { action: 'deny' };
  });
  mainWindow.webContents.on('will-navigate', (event, url) => {
    let local = false;
    try {
      local = new URL(url).origin === origin;
    } catch (_) {
      local = false;
    }
    if (local) return;
    event.preventDefault();
    if (/^https?:\/\//i.test(url)) shell.openExternal(url).catch(() => {});
  });
  mainWindow.on('closed', () => {
    mainWindow = null;
  });
  loadMainPage();
}

/* ------------------------------------------------------------------ */
/* Status banner + updater                                             */
/* ------------------------------------------------------------------ */

function sendStatus(payload) {
  if (mainWindow && !mainWindow.isDestroyed()) {
    mainWindow.webContents.send('desktop:status', payload);
  }
}

function setupAutoUpdater() {
  autoUpdater.autoDownload = false;
  autoUpdater.autoInstallOnAppQuit = true;
  autoUpdater.logger = {
    info: (message) => log(`[updater] ${message}`),
    warn: (message) => log(`[updater:warn] ${message}`),
    error: (message) => log(`[updater:error] ${message}`),
  };
  autoUpdater.on('checking-for-update', () => {
    sendStatus({ type: 'app', state: 'checking', message: '正在检查软件更新…' });
  });
  autoUpdater.on('update-not-available', () => {
    sendStatus({ type: 'app', state: 'idle', message: '软件已是最新版本' });
  });
  autoUpdater.on('update-available', async (info) => {
    sendStatus({
      type: 'app',
      state: 'available',
      message: `发现新版本 v${info.version}`,
    });
    const { response } = await dialog.showMessageBox(mainWindow, {
      type: 'info',
      title: '软件更新',
      message: `发现新版本 v${info.version}`,
      detail: '是否现在下载？下载完成后可选择重启安装，失败不会影响当前版本。',
      buttons: ['下载更新', '稍后'],
      defaultId: 0,
      cancelId: 1,
    });
    if (response !== 0) return;
    try {
      await autoUpdater.downloadUpdate();
    } catch (error) {
      log(`download update failed: ${error && error.message}`);
      sendStatus({ type: 'app', state: 'error', message: '软件更新下载失败，可继续使用当前版本' });
    }
  });
  autoUpdater.on('download-progress', (progress) => {
    const percent = Math.max(0, Math.min(100, Math.round(progress.percent || 0)));
    if (mainWindow && !mainWindow.isDestroyed()) {
      mainWindow.setProgressBar(percent / 100);
    }
    sendStatus({
      type: 'app',
      state: 'downloading',
      percent,
      message: `正在下载软件更新 ${percent}%`,
    });
  });
  autoUpdater.on('update-downloaded', async (info) => {
    if (mainWindow && !mainWindow.isDestroyed()) mainWindow.setProgressBar(-1);
    sendStatus({
      type: 'app',
      state: 'downloaded',
      message: '更新已下载完成，点击重启安装',
    });
    const { response } = await dialog.showMessageBox(mainWindow, {
      type: 'info',
      title: '软件更新',
      message: `新版本 v${info.version} 已下载完成`,
      detail: '重启应用后完成安装；选择「稍后」将在下次退出时自动安装。',
      buttons: ['立即重启安装', '稍后'],
      defaultId: 0,
      cancelId: 1,
    });
    if (response === 0) {
      quitting = true;
      stopBackend();
      autoUpdater.quitAndInstall();
    }
  });
  autoUpdater.on('error', (error) => {
    log(`updater error: ${error && (error.stack || error.message)}`);
    sendStatus({ type: 'app', state: 'error', message: '软件更新失败，当前版本不受影响' });
  });
}

function checkForAppUpdates(manual = false) {
  if (!app.isPackaged) {
    if (manual) {
      dialog.showMessageBox(mainWindow, {
        type: 'info',
        title: '软件更新',
        message: '当前为开发模式，自动更新仅在安装版可用。',
      });
    }
    return;
  }
  autoUpdater.checkForUpdates().catch((error) => {
    log(`check updates failed: ${error && error.message}`);
    sendStatus({ type: 'app', state: 'error', message: '检查软件更新失败，可继续使用当前版本' });
    if (manual) {
      dialog.showErrorBox('检查更新失败', String((error && error.message) || error));
    }
  });
}

/* ------------------------------------------------------------------ */
/* Model update (independent from app version)                         */
/* ------------------------------------------------------------------ */

async function checkModelUpdate(manual = true) {
  try {
    sendStatus({ type: 'model', state: 'checking', message: '正在检查模型更新…' });
    const info = await backendRequest('POST', '/api/desktop/model/check', {}, 30000);
    if (!info.ok) {
      sendStatus({
        type: 'model',
        state: 'error',
        message: '无法检查模型更新（离线仍可使用当前模型）',
      });
      if (manual) {
        dialog.showMessageBox(mainWindow, {
          type: 'warning',
          title: '模型更新',
          message: '无法连接模型更新服务',
          detail: info.reason || '请稍后重试，当前模型不受影响。',
        });
      }
      return info;
    }
    if (info.update_available) {
      const { response } = await dialog.showMessageBox(mainWindow, {
        type: 'info',
        title: '模型更新',
        message: `发现新模型 ${info.latest && info.latest.tag ? info.latest.tag : ''}`,
        detail:
          `当前版本：${info.current_version || '未安装'}\n` +
          '更新会下载到临时目录，校验 SHA256 并进行 ONNX 冒烟测试后原子切换；旧版本保留，可随时回滚。',
        buttons: ['下载并安装', '稍后'],
        defaultId: 0,
        cancelId: 1,
      });
      if (response === 0) return updateModel();
      sendStatus({ type: 'model', state: 'idle', message: '' });
      return info;
    }
    sendStatus({ type: 'model', state: 'idle', message: '' });
    if (manual) {
      dialog.showMessageBox(mainWindow, {
        type: 'info',
        title: '模型更新',
        message: info.reason === '已是最新模型' ? '模型已是最新版本' : '没有可用的模型更新',
        detail: info.reason || '',
      });
    }
    return info;
  } catch (error) {
    sendStatus({ type: 'model', state: 'error', message: '检查模型更新失败' });
    if (manual) dialog.showErrorBox('检查模型更新失败', String((error && error.message) || error));
    return null;
  }
}

async function updateModel() {
  try {
    sendStatus({ type: 'model', state: 'downloading', message: '正在下载并校验模型…' });
    const result = await backendRequest('POST', '/api/desktop/model/update', {}, 300000);
    sendStatus({ type: 'model', state: 'idle', message: '' });
    if (result.updated) {
      dialog.showMessageBox(mainWindow, {
        type: 'info',
        title: '模型更新',
        message: `模型已更新到 ${result.model_version}`,
        detail:
          `SHA256 校验与冒烟测试通过。` +
          (result.previous_version ? `\n上一版本 ${result.previous_version} 已保留，可在菜单中回滚。` : ''),
      });
    } else {
      dialog.showMessageBox(mainWindow, {
        type: 'info',
        title: '模型更新',
        message: '模型已是最新版本',
      });
    }
    return result;
  } catch (error) {
    sendStatus({ type: 'model', state: 'error', message: '模型更新失败，当前模型未受影响' });
    dialog.showErrorBox(
      '模型更新失败',
      `${String((error && error.message) || error)}\n\n当前模型未受影响，可继续使用或稍后重试。`
    );
    return null;
  }
}

async function rollbackModel() {
  try {
    const status = await backendRequest('GET', '/api/desktop/model/status', undefined, 15000);
    if (!status.previous) {
      dialog.showMessageBox(mainWindow, {
        type: 'info',
        title: '模型回滚',
        message: '没有可回滚的上一个模型版本',
      });
      return;
    }
    const { response } = await dialog.showMessageBox(mainWindow, {
      type: 'warning',
      title: '模型回滚',
      message: '回滚到上一个模型版本？',
      detail: `当前：${status.current && status.current.model_version}\n回滚到：${status.previous.model_version}`,
      buttons: ['回滚', '取消'],
      defaultId: 1,
      cancelId: 1,
    });
    if (response !== 0) return;
    const result = await backendRequest('POST', '/api/desktop/model/rollback', {}, 60000);
    dialog.showMessageBox(mainWindow, {
      type: 'info',
      title: '模型回滚',
      message: '已回滚到上一个模型版本',
      detail: `当前版本：${result.status && result.status.current && result.status.current.model_version}`,
    });
  } catch (error) {
    dialog.showErrorBox('模型回滚失败', String((error && error.message) || error));
  }
}

/* ------------------------------------------------------------------ */
/* IPC + menu                                                          */
/* ------------------------------------------------------------------ */

function setupIpc() {
  ipcMain.handle('desktop:store-secrets', (_event, patch) => storeSecrets(patch || {}));
  ipcMain.handle('desktop:get-info', () => ({
    version: app.getVersion(),
    platform: process.platform,
    userData: USER_DATA,
    dirs: DIRS,
  }));
  ipcMain.handle('desktop:check-app-update', () => {
    checkForAppUpdates(true);
    return { ok: true };
  });
  ipcMain.handle('desktop:check-model-update', () => checkModelUpdate(true));
  ipcMain.handle('desktop:update-model', () => updateModel());
  ipcMain.handle('desktop:rollback-model', () => rollbackModel());
  ipcMain.on('desktop:install-update', () => {
    if (app.isPackaged) {
      quitting = true;
      stopBackend();
      autoUpdater.quitAndInstall();
    }
  });
}

function setupMenu() {
  const template = [
    {
      label: '文件',
      submenu: [
        {
          label: '打开用户数据目录',
          click: () => shell.openPath(USER_DATA).catch(() => {}),
        },
        {
          label: '打开日志目录',
          click: () => shell.openPath(DIRS.logs).catch(() => {}),
        },
        { type: 'separator' },
        { role: 'quit', label: '退出' },
      ],
    },
    {
      label: '编辑',
      submenu: [
        { role: 'undo', label: '撤销' },
        { role: 'redo', label: '重做' },
        { type: 'separator' },
        { role: 'cut', label: '剪切' },
        { role: 'copy', label: '复制' },
        { role: 'paste', label: '粘贴' },
        { role: 'selectAll', label: '全选' },
      ],
    },
    {
      label: '模型',
      submenu: [
        { label: '检查模型更新', click: () => checkModelUpdate(true) },
        { label: '立即更新模型', click: () => updateModel() },
        { type: 'separator' },
        { label: '回滚到上一个模型', click: () => rollbackModel() },
      ],
    },
    {
      label: '更新',
      submenu: [{ label: '检查软件更新', click: () => checkForAppUpdates(true) }],
    },
    {
      label: '视图',
      submenu: [
        { role: 'reload', label: '重新加载' },
        { role: 'toggleDevTools', label: '开发者工具' },
        { type: 'separator' },
        { role: 'resetZoom', label: '实际大小' },
        { role: 'zoomIn', label: '放大' },
        { role: 'zoomOut', label: '缩小' },
        { type: 'separator' },
        { role: 'togglefullscreen', label: '全屏' },
      ],
    },
    {
      label: '帮助',
      submenu: [
        {
          label: '关于 Chess Coach',
          click: () => {
            dialog.showMessageBox(mainWindow, {
              type: 'info',
              title: '关于',
              message: `Chess Coach v${app.getVersion()}`,
              detail: `数据目录：${USER_DATA}\n日志目录：${DIRS.logs}`,
            });
          },
        },
      ],
    },
  ];
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

/* ------------------------------------------------------------------ */
/* Bootstrap                                                           */
/* ------------------------------------------------------------------ */

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });

  app.whenReady().then(async () => {
    ensureDirs();
    seedResources();
    setupIpc();
    setupMenu();
    setupAutoUpdater();
    try {
      await startBackend();
    } catch (error) {
      const message = String((error && error.message) || error);
      log(`startup failed: ${message}`);
      dialog.showErrorBox('Chess Coach 启动失败', message);
      app.quit();
      return;
    }
    createWindow();
    if (app.isPackaged) {
      setTimeout(() => checkForAppUpdates(false), 6000);
    }
    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0 && backendInfo) createWindow();
    });
  });

  app.on('window-all-closed', () => {
    if (process.platform !== 'darwin') app.quit();
  });

  app.on('before-quit', () => {
    quitting = true;
    stopBackend();
  });
}
