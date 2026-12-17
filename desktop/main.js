'use strict';

const {
  app,
  BrowserWindow,
  Menu,
  dialog,
  ipcMain,
  shell,
} = require('electron');
const { autoUpdater } = require('electron-updater');
const { spawn, spawnSync } = require('child_process');
const crypto = require('crypto');
const fs = require('fs');
const net = require('net');
const path = require('path');

const PACKAGE = require('./package.json');
const TEST_CHANNEL = PACKAGE.coachPreview === true;
const EDITION = (PACKAGE.coachEdition === 'full' || (!app.isPackaged && process.env.CHESS_COACH_EDITION==='full')) ? 'full' : 'lite';
const APP_NAME = TEST_CHANNEL ? 'chess-coach-portable' : 'chess-coach';
app.setName(APP_NAME);

const REPO_ROOT = path.resolve(__dirname, '..');
const customProfile = app.commandLine.getSwitchValue('user-data-dir');
const USER_DATA = customProfile && path.isAbsolute(customProfile)
  ? path.resolve(customProfile) : path.join(app.getPath('appData'), APP_NAME);
app.setPath('userData', USER_DATA);
app.setPath('sessionData', USER_DATA);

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

const APPEARANCE_PATTERN = /^CC2-[01][01][012][012][01][01]-(?:[3-6][0-9]|70)$/;
const APPEARANCE_PATH = path.join(DIRS.data, 'appearance-v2.txt');

function readAppearance() {
  try {
    const stat = fs.lstatSync(APPEARANCE_PATH);
    if (!stat.isFile() || stat.size !== 13) return '';
    const value = fs.readFileSync(APPEARANCE_PATH, 'utf8');
    return APPEARANCE_PATTERN.test(value) ? value : '';
  } catch (_) {
    return '';
  }
}

function saveAppearance(value) {
  if (typeof value !== 'string' || value.length !== 13 || !APPEARANCE_PATTERN.test(value)) {
    return { ok: false };
  }
  const pending = APPEARANCE_PATH + '.' + crypto.randomUUID() + '.tmp';
  try {
    fs.writeFileSync(pending, value, { flag: 'wx', mode: 0o600 });
    fs.renameSync(pending, APPEARANCE_PATH);
    return { ok: true };
  } catch (_) {
    log('appearance preferences could not be saved');
    return { ok: false };
  } finally {
    try { fs.unlinkSync(pending); } catch (_) { /* only our own temporary file */ }
  }
}

let mainWindow = null;
let backendProc = null;
let backendInfo = null;
let backendExited = false;
let updateReady = false;

const origin = () => backendInfo ? 'http://127.0.0.1:' + backendInfo.port : null;
const proof = (token, text) => crypto.createHmac('sha256', token).update(text).digest('hex');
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
    if (!app.isPackaged) seedEngine();
    seedKnowledge();
    seedDatabase();
  } catch (error) {
    log(`seed failure: ${error && error.stack}`);
  }
}

/* ------------------------------------------------------------------ */
/* CodeBuddy: only the main process can choose a local wheel.           */
/* ------------------------------------------------------------------ */

async function installCodeBuddy(offline) {
  let source;
  if (offline) {
    const selection = await dialog.showOpenDialog(mainWindow, {
      title: '选择 CodeBuddy Agent SDK 0.3.303 官方文件',
      properties: ['openFile'],
      filters: [{ name: 'Python wheel', extensions: ['whl'] }],
    });
    if (selection.canceled) return { cancelled: true };
    source = selection.filePaths[0];
    if (!source || !path.isAbsolute(source)) throw new Error('请选择本机官方 SDK 文件。');
  } else {
    const choice = await dialog.showMessageBox(mainWindow, {
      type: 'question', title: '获取 CodeBuddy SDK',
      message: '从官方 PyPI 下载 CodeBuddy Agent SDK 0.3.303（含运行程序）？',
      detail: '仅安装到本应用的数据目录。约 75 MB，校验通过后才可使用。请先阅读设置页中的腾讯服务协议；下载不会登录或调用模型。',
      buttons: ['下载并校验', '取消'], cancelId: 1, defaultId: 0,
    });
    if (choice.response !== 0) return { cancelled: true };
  }
  return backendRequest('POST', '/api/desktop/codebuddy/install', { source }, 300000);
}

async function configureCodeBuddy(action) {
  let body;
  if (action === 'choose') {
    const selection = await dialog.showOpenDialog(mainWindow, {
      title: '选择 CodeBuddy Python SDK 或 Python 环境文件夹',
      properties: ['openDirectory'],
    });
    if (selection.canceled || selection.filePaths.length !== 1) return { cancelled: true };
    body = { directory: selection.filePaths[0] };
  } else if (action === 'auto') {
    body = { auto: true };
  } else if (action === 'cn' || action === 'intl') {
    body = { region: action };
  } else {
    throw new Error('无效的 CodeBuddy 设置');
  }
  return backendRequest('POST', '/api/desktop/codebuddy/config', body);
}

async function openCodeBuddyLocation() {
  const { ready, install_dir: dir } = await backendRequest('GET', '/api/desktop/codebuddy/status');
  if (!ready || typeof dir !== 'string' || !path.isAbsolute(dir) || /^[\\/]{2}/.test(dir) || !fs.statSync(dir).isDirectory()) {
    throw new Error('当前 CodeBuddy SDK 文件夹不存在，请重新检测。');
  }
  const failure = await shell.openPath(dir);
  if (failure) throw new Error('无法打开这个文件夹。可复制设置页显示的路径。');
  return true;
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
  // Never hand a packaged SDK an arbitrary shell full of developer secrets.
  // Web builds and developer mode are kept separate from distributed testers.
  const safeKey = /^(PATH|PATHEXT|SYSTEMROOT|WINDIR|COMSPEC|TEMP|TMP|TMPDIR|PROGRAMDATA|PROGRAMFILES(?:\(X86\))?|PROGRAMW6432|COMMONPROGRAMFILES(?:\(X86\))?|COMMONPROGRAMW6432|LOCALAPPDATA|APPDATA|USERPROFILE|USERDOMAIN|USERNAME|HOME|HOMEPATH|HOMEDRIVE|LANG|LANGUAGE|LC_[A-Z_]+|TZ|PROCESSOR_ARCHITECTURE|PROCESSOR_IDENTIFIER|NUMBER_OF_PROCESSORS|OS|SYSTEMDRIVE|__CF_USER_TEXT_ENCODING|CHESS_COACH_VIDEO_MODEL)$/i;
  const env = app.isPackaged
    ? Object.fromEntries(Object.entries(process.env).filter(([key]) => safeKey.test(key)))
    : { ...process.env };
  for (const key of Object.keys(env)) {
    if (/^(CODEBUDDY_|OPENAI_|ANTHROPIC_|DEEPSEEK_|CHESS_COACH_(API_|BRAVE_|CODEBUDDY_|WORKBUDDY_|DEFAULT_PROVIDER|MODEL$))/i.test(key)) {
      delete env[key];
    }
  }
  if (app.isPackaged) {
    delete env.CHESS_ENGINE;
    delete env.CHESS_COACH_MODEL_PATH;
  }
  Object.assign(env, {
    CHESS_COACH_SDK_CWD: process.cwd(),
    CHESS_COACH_SDK_APP_DIR: path.dirname(app.getPath('exe')),
    CHESS_COACH_DESKTOP: '1',
    CHESS_COACH_EDITION: EDITION,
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
    CHESS_COACH_ENGINE_DIR: app.isPackaged ? path.join(process.resourcesPath, 'engine') : DIRS.engine,
    CHESS_COACH_VERSION: app.getVersion(),
    PYTHONIOENCODING: 'utf-8',
    PYTHONUTF8: '1',
  });
  for (const name of ['VIRTUAL_ENV', 'CONDA_PREFIX', 'PYTHONUSERBASE', 'PYENV_ROOT', 'UV_TOOL_DIR']) {
    if (process.env[name]) env['CHESS_COACH_SDK_' + name] = process.env[name];
  }
  return env;
}


async function chooseLocal(title, props, exts) {
  const options={title,properties:props};
  if(exts) options.filters=[{name:title,extensions:exts}];
  const r=await dialog.showOpenDialog(mainWindow,options);
  return !r.canceled&&r.filePaths.length===1?r.filePaths[0]:null;
}
function defaultExportDirectory() {
  // Known-folder lookup can fail on clean or redirected Windows profiles.
  for (const key of ['documents', 'downloads', 'home']) {
    try {
      const directory=app.getPath(key);
      if(path.isAbsolute(directory) && fs.statSync(directory).isDirectory())return directory;
    } catch (_) {}
  }
  return USER_DATA;
}
async function mediaCommand(action,arg) {
  const api='/api/desktop/media/';
  if(action==='import') {
    if(!['tutorial','knowledge'].includes(arg))throw new Error('无效的资料类型。');
    const tutorial=arg==='tutorial';
    const source=await chooseLocal(tutorial?'选择已有教程文件夹':'选择有来源和许可的知识库 JSONL',
       [tutorial?'openDirectory':'openFile'],tutorial?undefined:['jsonl']);
    return source?backendRequest('POST',api+arg,{source},300000):{cancelled:true};
  }
  if(EDITION!=='full')throw new Error('请使用完整版。');
  if(action==='choose'){
    if(!['pgn','tutorial','tutorial-subtitle'].includes(arg))throw new Error('无效任务类型。');
    const source=await chooseLocal('选择本机二维棋盘视频',['openFile'],['mp4','m4v','webm','mov','mkv','avi']);
    if(!source)return {cancelled:true};
    let subtitle;
    if(arg==='tutorial-subtitle'){
      subtitle=await chooseLocal('选择该视频的字幕文件',['openFile'],['srt','vtt']);
      if(!subtitle)return {cancelled:true};
    }
    return backendRequest('POST',api+'jobs',{source,subtitle,tutorial:arg!=='pgn'});
  }
  if(action==='online'){
    const {url,mode,review}=arg||{};
    if(typeof url!=='string'||url.length>2000||!['probe','subtitles','tutorial'].includes(mode))throw new Error('无效任务。');
    return backendRequest('POST',api+'online',{url,mode,review_subtitles:review===true});
  }
  const {id,subtitles}=arg||{};
  if(typeof id!=='string'||!/^[a-f0-9]{32}$/.test(id))throw new Error('无效任务编号。');
  if(action==='pause'||action==='resume')return backendRequest('POST',api+'jobs/'+id+'/'+action,{});
  if(action==='cancel')return backendRequest('POST',api+'jobs/'+id+'/cancel',{});
  if(action!=='save'||!backendInfo)throw new Error('无法执行操作。');
  const file=subtitles?'transcript.json':'all.pgn', ext=subtitles?'json':'pgn';
  const r=await dialog.showSaveDialog(mainWindow,{title:subtitles?'保存字幕':'保存本地棋谱',
    defaultPath:path.join(defaultExportDirectory(),file),filters:[{name:ext.toUpperCase(),extensions:[ext]}]});
  if(r.canceled||!r.filePath)return {cancelled:true};
  const res=await fetch(origin()+api+'jobs/'+id+(subtitles?'/subtitles':'/pgn'),
   {redirect:'error',headers:{'x-chess-coach-token':backendInfo.token},signal:AbortSignal.timeout(30000)});
  const size=Number(res.headers.get('content-length'));
  if(!res.ok||!Number.isSafeInteger(size)||size<1||size>32*1024*1024)throw new Error('无法安全读取导出文件。');
  const bytes=Buffer.from(await res.arrayBuffer());
  if(bytes.length!==size)throw new Error('导出文件长度不符。');
  fs.writeFileSync(r.filePath,bytes);
  return {saved:true};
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
    const child = backendProc;
    // Avoid copying raw model or SDK output into a persistent log.
    child.stdout.resume();
    child.stderr.resume();
    child.once('close', () => logStream.end());
    backendProc.on('error', (error) => {
      backendExited = true;
      logStream.write(`\n[spawn error] ${error && error.stack}\n`);
      log(`backend spawn error: ${error && error.message}`);
    });
    backendProc.on('exit', (code, signal) => {
      if (child !== backendProc) return;
      backendInfo = null;
      backendExited = true;
      backendProc = null;
      logStream.write(`\n[backend exited] code=${code} signal=${signal}\n`);
      log(`backend exited code=${code} signal=${signal}`);
      if (!quitting && !startingBackend) handleBackendCrash(code, signal);
    });
    const deadline = Date.now() + 45000;
    while (Date.now() < deadline) {
      if (backendExited) {
        throw new Error(`后端启动失败，请查看日志：${logFile}`);
      }
      try {
        const challenge = crypto.randomBytes(32).toString('hex');
        const response = await fetch('http://127.0.0.1:' + port + '/health?challenge=' + challenge, {
          signal: AbortSignal.timeout(1200), redirect: 'error',
        });
        if (response.ok && (await response.json()).proof === proof(token, 'health:' + challenge)
            && child === backendProc && !quitting) {
          backendInfo = { port, token };
          log(`backend ready on 127.0.0.1:${port}`);
          return;
        }
      } catch (error) {
        if (backendInfo) throw error;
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
  backendInfo = null;
  if (!proc) return;
  if (process.platform === 'win32' && proc.pid) {
    const result = spawnSync('taskkill', ['/pid', String(proc.pid), '/T', '/F'], {
      windowsHide: true, stdio: 'ignore', timeout: 4000,
    });
    if (result.status === 0) return;
  }
  try { proc.kill(); } catch (_) { /* already stopped */ }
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
  mainWindow.loadURL(origin() + '/');
}

async function backendRequest(method, route, body, timeoutMs = 30000) {
  if (!backendInfo) throw new Error('后端尚未启动');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(`http://127.0.0.1:${backendInfo.port}${route}`, {
      method, redirect: 'error',
      headers: {
        'x-chess-coach-control': proof(backendInfo.token, 'desktop-control'),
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
  const appearance = readAppearance();
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 920,
    minWidth: 1024,
    minHeight: 700,
    show: false,
    backgroundColor: appearance.startsWith('CC2-1') ? '#161815' : '#f7f3e9',
    title: TEST_CHANNEL ? 'Chess Coach 内测版' : 'Chess Coach',
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      additionalArguments: ['--chess-coach-edition=' + EDITION, '--chess-coach-appearance=' + appearance],
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      partition: 'coach-' + crypto.randomUUID(),
      spellcheck: false,
    },
  });
  const contents = mainWindow.webContents;
  contents.session.setPermissionRequestHandler((_webContents, _permission, reply) => reply(false));
  contents.session.webRequest.onBeforeSendHeaders((details, reply) => {
    const headers = details.requestHeaders;
    for (const key of Object.keys(headers)) {
      if (/^x-chess-coach-/i.test(key)) delete headers[key];
    }
    if (backendInfo && new URL(details.url).origin === origin() && details.webContentsId === contents.id) {
      headers['x-chess-coach-token'] = backendInfo.token;
    }
    reply({ requestHeaders: headers });
  });
  const isBackendOrigin = (url) => {
    try { return backendInfo !== null && new URL(url).origin === origin(); }
    catch (_) { return false; }
  };
  contents.on('will-redirect', (event, legacyUrl) => {
    if (!isBackendOrigin(event.url ?? legacyUrl)) event.preventDefault();
  });
  mainWindow.once('ready-to-show', () => mainWindow.show());
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (/^https?:\/\//i.test(url)) shell.openExternal(url).catch(() => {});
    return { action: 'deny' };
  });
  mainWindow.webContents.on('will-navigate', (event, legacyUrl) => {
    const url = event.url ?? legacyUrl;
    if (isBackendOrigin(url)) return;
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
  autoUpdater.autoInstallOnAppQuit = false;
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
    updateReady = true;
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
      detail: '选择「稍后」不会在退出时自动安装，可点击更新提示重启安装。',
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
  if (TEST_CHANNEL) {
    if (manual) sendStatus({ type: 'app', state: 'idle', message: '内测版不自动升级，请使用测试发放的新安装包。' });
    return;
  }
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
      if (response === 0) return updateModel(info.latest);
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

async function updateModel(confirmed) {
  if (!confirmed) return checkModelUpdate(true);
  try {
    sendStatus({ type: 'model', state: 'downloading', message: '正在下载并校验模型…' });
    const result = await backendRequest('POST', '/api/desktop/model/update', { tag: confirmed.tag, sha256: confirmed.manifest.sha256 }, 300000);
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
  function trusted(event, allowsPath = name => name === '/') {
    const contents = mainWindow?.webContents;
    if (!backendInfo || !contents || event.sender !== contents || !event.senderFrame ||
        event.senderFrame !== contents.mainFrame) return false;
    try {
      const url = new URL(event.senderFrame.url);
      return url.origin === origin() && allowsPath(url.pathname);
    } catch (_) {
      return false;
    }
  }
  function handle(channel, fn) {
    ipcMain.handle(channel, (event, ...args) => {
      if (!trusted(event)) throw new Error('非受信任窗口');
      return fn(event, ...args);
    });
  }
  ipcMain.handle('desktop:appearance', (event, value) => {
    const pages = ['/', '/static/coach-analysis.html', '/static/review-lab/index.html', '/static/tutorial/index.html'];
    if (!trusted(event, name => pages.includes(name) || /^\/tutorial\/[a-f0-9]{24}$/.test(name))) {
      throw new Error('非受信任窗口');
    }
    return saveAppearance(value);
  });
  handle('desktop:media', (_event, action, arg) => mediaCommand(action, arg));
  handle('desktop:install-codebuddy', (_event, offline) => installCodeBuddy(offline === true));
  handle('desktop:configure-codebuddy', (_event, action) => configureCodeBuddy(action));
  handle('desktop:open-codebuddy-location', () => openCodeBuddyLocation());
  handle('desktop:get-info', () => ({
    version: app.getVersion(),
    platform: process.platform,
    userData: USER_DATA,
    dirs: DIRS,
  }));
  handle('desktop:check-app-update', () => {
    checkForAppUpdates(true);
    return { ok: true };
  });
  handle('desktop:check-model-update', () => checkModelUpdate(true));
  handle('desktop:update-model', () => updateModel());
  handle('desktop:rollback-model', () => rollbackModel());
  ipcMain.on('desktop:install-update', (event) => {
    if (trusted(event) && updateReady && app.isPackaged) {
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
      visible: !TEST_CHANNEL,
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
    if (!TEST_CHANNEL) setupAutoUpdater();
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
    if (app.isPackaged && !TEST_CHANNEL) {
      setTimeout(() => checkForAppUpdates(false), 6000);
    }
    app.on('activate', async () => {
      if (quitting || startingBackend || BrowserWindow.getAllWindows().length) return;
      try {
        if (!backendInfo) await startBackend();
        createWindow();
      } catch (error) {
        dialog.showErrorBox('无法启动服务', error.message);
        app.quit();
      }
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
