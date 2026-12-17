'use strict';

const { contextBridge, ipcRenderer } = require('electron');
const appearanceArg = '--chess-coach-appearance=';

contextBridge.exposeInMainWorld('chessDesktop', {
  isDesktop: true,
  platform: process.platform,
  edition: process.argv.includes('--chess-coach-edition=full') ? 'full' : 'lite',
  appearance: (process.argv.find(arg => arg.startsWith(appearanceArg)) || '').slice(appearanceArg.length),
  saveAppearance: value => ipcRenderer.invoke('desktop:appearance', value),
  chooseMedia: (mode) => ipcRenderer.invoke('desktop:media','choose',mode),
  importMediaData: (kind) => ipcRenderer.invoke('desktop:media','import',kind),
  saveMediaResult: (id, subtitles) => ipcRenderer.invoke('desktop:media','save',{id,subtitles:subtitles===true}),
  startMediaOnline: (url, mode, review) => ipcRenderer.invoke('desktop:media','online',{url,mode,review:review===true}),
  pauseMediaJob: (id, resume=false) => ipcRenderer.invoke('desktop:media',resume?'resume':'pause',{id}),
  cancelMediaJob: (id) => ipcRenderer.invoke('desktop:media','cancel',{id}),
  installCodeBuddy: (offline = false) => ipcRenderer.invoke('desktop:install-codebuddy', offline === true),
  configureCodeBuddy: (action) => ipcRenderer.invoke('desktop:configure-codebuddy', action),
  openCodeBuddyLocation: () => ipcRenderer.invoke('desktop:open-codebuddy-location'),
  getInfo: () => ipcRenderer.invoke('desktop:get-info'),
  checkAppUpdate: () => ipcRenderer.invoke('desktop:check-app-update'),
  checkModelUpdate: () => ipcRenderer.invoke('desktop:check-model-update'),
  updateModel: () => ipcRenderer.invoke('desktop:update-model'),
  rollbackModel: () => ipcRenderer.invoke('desktop:rollback-model'),
  installUpdate: () => ipcRenderer.send('desktop:install-update'),
});

/* 轻量更新状态条：软件更新下载进度 / 模型更新提示（不侵入原有页面结构） */
window.addEventListener('DOMContentLoaded', () => {
  const banner = document.createElement('div');
  banner.id = 'chess-desktop-banner';
  banner.setAttribute('role', 'status');
  banner.style.cssText = [
    'position:fixed', 'right:18px', 'bottom:18px', 'z-index:2147483647',
    'max-width:360px', 'padding:10px 14px', 'border-radius:10px',
    'background:rgba(20,22,26,.94)', 'color:#f2f4f8',
    'font:13px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif',
    'box-shadow:0 8px 28px rgba(0,0,0,.35)', 'border:1px solid rgba(255,255,255,.14)',
    'display:none', 'white-space:pre-wrap', 'cursor:default',
  ].join(';');
  const text = document.createElement('div');
  const bar = document.createElement('div');
  bar.style.cssText = 'height:4px;margin-top:8px;border-radius:2px;background:rgba(255,255,255,.16);overflow:hidden;display:none';
  const fill = document.createElement('div');
  fill.style.cssText = 'height:100%;width:0;background:#7cc4ff;transition:width .2s';
  bar.appendChild(fill);
  banner.append(text, bar);
  document.body.appendChild(banner);
  let hideTimer = null;

  function show(message, percent, persist) {
    text.textContent = message;
    if (typeof percent === 'number') {
      bar.style.display = 'block';
      fill.style.width = `${percent}%`;
    } else {
      bar.style.display = 'none';
    }
    banner.style.display = 'block';
    banner.style.cursor = persist ? 'pointer' : 'default';
    if (hideTimer) clearTimeout(hideTimer);
    if (!persist) {
      hideTimer = setTimeout(() => {
        banner.style.display = 'none';
      }, 8000);
    }
  }

  banner.addEventListener('click', () => {
    if (banner.dataset.install === '1') {
      banner.dataset.install = '0';
      ipcRenderer.send('desktop:install-update');
    }
  });

  ipcRenderer.on('desktop:status', (_event, payload) => {
    if (!payload || !payload.message) {
      banner.style.display = 'none';
      return;
    }
    const downloaded = payload.type === 'app' && payload.state === 'downloaded';
    banner.dataset.install = downloaded ? '1' : '0';
    show(payload.message, payload.percent, downloaded);
  });
});
