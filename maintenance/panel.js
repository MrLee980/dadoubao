const $ = (id) => document.getElementById(id);
let csrf,
  user,
  state,
  file,
  target,
  installing = '',
  remote = null,
  wasBusy = false,
  timer;
function msg(text = '', id = 'error') {
  const el = $(id);
  el.textContent = text;
  el.hidden = !text;
}
async function api(path, body, extra = {}) {
  const binary = body instanceof Blob;
  const res = await fetch('/maintenance/' + path, {
    method: body ? 'POST' : 'GET',
    headers: {
      'X-CSRFToken': csrf || '',
      'Content-Type': binary ? 'application/octet-stream' : 'application/json',
      ...extra,
    },
    body: binary ? body : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({ error: '服务正在重启，请稍后刷新' }));
  if (res.status === 401) location.reload();
  if (!res.ok) throw Error(data.error || '请求失败，请重试');
  if (data.csrf) {
    csrf = data.csrf;
    user = data.user;
  }
  return data;
}
function element(tag, text, style = '') {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = style;
  return el;
}
function ask(number, kind, source = 'local') {
  if (state.phase) return;
  target = number;
  installing = source;
  $('authorization').reset();
  msg('', 'problem');
  $('title').textContent = kind + ' v' + number;
  $('identity').value = user.login;
  $('authOtp').hidden = !user.otp;
  $('authorization').elements.otp.required = user.otp;
  $('confirm').showModal();
}
function resetFile() {
  file = null;
  $('file').value = '';
  $('package').hidden = true;
}
function render() {
  $('active').textContent = 'v' + state.active;
  $('count').textContent = Object.keys(state.installed).length + ' 个';
  $('health').textContent = state.phase ? '切换中' : state.online ? '运行正常' : '服务离线';
  $('health').className = state.phase || !state.online ? 'warn' : 'ok';
  $('fingerprint').textContent = state.fingerprint;
  $('progress').hidden = !state.phase;
  $('phase').textContent = state.phase;
  $('file').disabled = !!state.phase;
  $('recheck').disabled = !!state.phase;
  $('onlineInstall').disabled = !!state.phase;
  $('versions').replaceChildren();
  for (const n of Object.keys(state.installed).sort((a, b) => b.localeCompare(a, 'en', { numeric: true }))) {
    const row = element('div', '', 'entry');
    const label = element('div', '');
    label.append(element('b', 'v' + n), element('p', state.installed[n]));
    row.append(label);
    if (n === state.active && state.online) row.append(element('span', '当前版本', 'ok'));
    else {
      const action =
        n === state.active
          ? '重启'
          : n.localeCompare(state.active, 'en', { numeric: true }) < 0
            ? '回退至'
            : '切换至';
      const button = element('button', action + ' v' + n);
      button.disabled = !!state.phase;
      button.onclick = () => ask(n, action);
      row.append(button);
    }
    $('versions').append(row);
  }
  $('history').replaceChildren();
  if (!state.history.length) $('history').append(element('p', '暂无升级或回退记录'));
  for (const h of state.history) {
    const row = element('div', '', 'entry');
    const label = element('div', '');
    label.append(
      element('b', h.kind + ' · v' + h.previous + ' → v' + h.version),
      element('p', h.message),
      element(
        'small',
        new Date(h.time).toLocaleString() + ' · ' + h.actor + (h.snapshot ? ' · 备份 ' + h.snapshot : ''),
      ),
    );
    row.append(label, element('span', h.ok ? '成功' : '失败', h.ok ? 'ok' : 'warn'));
    $('history').append(row);
  }
}
async function refresh() {
  clearTimeout(timer);
  try {
    state = await api('status');
    render();
    msg(state.problem);
    $('workspace').hidden = false;
    if (state.phase) timer = setTimeout(refresh, 1000);
    else if (wasBusy) checkUpdate();
    wasBusy = !!state.phase;
  } catch (e) {
    msg(e.message);
    if (state?.phase) timer = setTimeout(refresh, 3000);
  }
}
async function enter() {
  $('logout').hidden = !user;
  $('login').hidden = !!user;
  if (!user) return;
  if (!user.admin || user.temporary) {
    msg('仅正式管理员可操作，请退出后切换账号，或返回档案库修改临时密码。');
    return;
  }
  await refresh();
  checkUpdate();
}
$('logout').onclick = async () => {
  try {
    await api('logout', {});
    location.reload();
  } catch (e) {
    msg(e.message);
  }
};
$('login').onsubmit = async (e) => {
  e.preventDefault();
  msg();
  try {
    const d = await api('login', Object.fromEntries(new FormData(e.target)));
    if (d.challenge) {
      $('loginOtp').hidden = false;
      $('login').elements.otp.required = true;
      return;
    }
    e.target.reset();
    await enter();
  } catch (err) {
    msg(err.message);
  }
};
async function inspect(candidate) {
  if (!candidate || state.phase) return;
  msg();
  resetFile();
  if (candidate.size > 6 * 1024 * 1024) {
    msg('升级包超过 6 MiB');
    return;
  }
  $('file').disabled = true;
  try {
    const m = await api('inspect', candidate);
    file = candidate;
    $('packageName').textContent = 'v' + m.version + ' · 签名已验证';
    $('notes').textContent = m.notes;
    $('package').hidden = false;
    $('install').onclick = () => ask(m.version, '安装', 'upload');
  } catch (e) {
    msg(e.message);
  } finally {
    $('file').disabled = false;
  }
}
$('file').onchange = (e) => inspect(e.target.files[0]);
$('drop').ondragover = (e) => e.preventDefault();
$('drop').ondrop = (e) => {
  e.preventDefault();
  if (!$('file').disabled) inspect(e.dataTransfer.files[0]);
};
$('cancel').onclick = () => $('confirm').close();
$('confirm').onclose = () => $('authorization').reset();
$('authorization').onsubmit = async (e) => {
  e.preventDefault();
  msg('', 'problem');
  $('apply').disabled = true;
  try {
    const opts = { ...Object.fromEntries(new FormData(e.target)), target, expected: state.active };
    if (installing === 'upload') {
      const header = new TextEncoder().encode(JSON.stringify(opts));
      await api('activate', new Blob([header, file]), { 'X-Options-Size': String(header.length) });
    } else if (installing === 'remote') {
      await api('activate', {
        ...opts,
        remote: { url: remote.url, version: remote.version, proxy: usingProxy() },
      });
    } else await api('activate', opts);
    $('confirm').close();
    msg();
    resetFile();
    state.phase = '正在切换版本';
    render();
    await refresh();
  } catch (err) {
    msg(err.message, 'problem');
  } finally {
    $('apply').disabled = false;
  }
};
function cmp(a, b) {
  const x = String(a).split('.').map(Number);
  const y = String(b).split('.').map(Number);
  for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) - (y[i] || 0);
  return 0;
}
function proxyPrefix() {
  return (state && state.proxy) || '';
}
function proxies() {
  return (state && state.proxies) || (proxyPrefix() ? [proxyPrefix()] : []);
}
function usingProxy() {
  return !!proxyPrefix() && $('srcProxy').checked;
}
function selectedLink() {
  const direct = $('download').dataset.direct;
  if (!direct) return '';
  return usingProxy() ? proxyPrefix() + direct : direct;
}
/** 按所选线路（GitHub 官方 / 代理）刷新下载链接与「更新链接」展示 */
function syncSource() {
  const direct = $('download').dataset.direct;
  const link = selectedLink();
  $('download').href = link || '#';
  $('linkRow').hidden = !direct;
  $('linkText').textContent = link;
  $('srcOfficial').title = direct || '';
  $('srcProxy').title = proxies().map((p) => p + (direct || '')).join('\n');
}
function showUpdate(text, notes, opts = {}) {
  $('checkText').textContent = text;
  $('checkNotes').textContent = notes || '';
  $('onlineInstall').hidden = !opts.install;
  $('download').dataset.direct = opts.download || (opts.pkg && opts.pkg.url) || '';
  $('download').hidden = !$('download').dataset.direct;
  $('download').textContent = '下载升级包';
  $('proxyName').textContent = proxyPrefix().replace(/^https?:\/\//, '').replace(/\/$/, '');
  $('sources').hidden = !proxyPrefix() || !$('download').dataset.direct;
  remote = opts.install ? opts.pkg : null;
  syncSource();
}
async function browserCheck(serverMsg) {
  $('checkText').textContent = '服务器无法连接 GitHub，正在用浏览器检查…';
  try {
    const res = await fetch(
      'https://api.github.com/repos/MrLee980/dadoubao/releases?per_page=30',
      { headers: { Accept: 'application/vnd.github+json' } },
    );
    if (!res.ok) throw Error('HTTP ' + res.status);
    const list = await res.json();
    let best = null;
    for (const r of list) {
      if (!r || r.draft || r.prerelease) continue;
      const v = String(r.tag_name || '').replace(/^v/i, '');
      if (!/^\d+\.\d+\.\d+$/.test(v)) continue;
      const asset = (r.assets || []).find((a) => String(a.name || '').endsWith('.zdup'));
      if (!asset || !asset.browser_download_url) continue;
      if (!best || cmp(v, best.version) > 0)
        best = {
          version: v,
          notes: String(r.body || '').trim().slice(0, 800),
          url: asset.browser_download_url,
          size: Number(asset.size) || 0,
        };
    }
    if (!best) throw Error('GitHub 发布页没有网页升级包');
    if (cmp(best.version, state.active) > 0) {
      const kb = '约 ' + Math.max(1, Math.round(best.size / 1024)) + ' KiB';
      showUpdate(
        '发现新版本 v' + best.version,
        [best.notes, kb, '点「下载升级包」，下载后拖入下方上传区安装'].filter(Boolean).join(' · '),
        { download: best.url },
      );
    } else showUpdate('已是最新版本 v' + state.active, '');
  } catch (err) {
    showUpdate(
      '检查更新失败',
      (serverMsg ? serverMsg + '；' : '') +
        '也可以从 GitHub Releases 手动下载 .zdup 升级包后上传' +
        (err && err.message ? '（' + err.message + '）' : ''),
    );
  }
}
async function checkUpdate() {
  if (!state || state.phase) return;
  remote = null;
  $('onlineInstall').hidden = true;
  $('download').hidden = true;
  $('download').dataset.direct = '';
  $('sources').hidden = true;
  $('linkRow').hidden = true;
  $('recheck').disabled = true;
  $('checkText').textContent = '正在检查 GitHub 新版本…';
  $('checkNotes').textContent = '';
  try {
    const d = await api('check');
    const l = d.latest;
    const extra = [l.notes, l.size ? '约 ' + Math.max(1, Math.round(l.size / 1024)) + ' KiB' : '']
      .filter(Boolean)
      .join(' · ');
    if (l.newer) {
      showUpdate(
        '发现新版本 v' + l.version,
        (extra ? extra + ' · ' : '') +
          '已自动获取更新链接：点「安装此版本」由服务器下载并验证签名后切换，或选择线路后点「下载升级包」手动上传',
        { install: true, pkg: l, download: l.url },
      );
    } else {
      showUpdate(
        '已是最新版本 v' + d.current,
        l.version === d.current ? extra : 'GitHub 最新网页升级包为 v' + l.version + '，无需更新',
      );
    }
  } catch (e) {
    await browserCheck(e.message);
  } finally {
    $('recheck').disabled = !!state?.phase;
  }
}
$('srcOfficial').onchange = () => syncSource();
$('srcProxy').onchange = () => syncSource();
$('recheck').onclick = () => checkUpdate();
$('onlineInstall').onclick = () => {
  if (remote) ask(remote.version, '安装', 'remote');
};
api('session')
  .then(enter)
  .catch((e) => msg(e.message));
