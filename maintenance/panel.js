const $ = (id) => document.getElementById(id);
let csrf,
  user,
  state,
  file,
  target,
  installing = false,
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
function ask(number, kind, upload = false) {
  if (state.phase) return;
  target = number;
  installing = upload;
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
    $('install').onclick = () => ask(m.version, '安装', true);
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
    if (installing) {
      const header = new TextEncoder().encode(JSON.stringify(opts));
      await api('activate', new Blob([header, file]), { 'X-Options-Size': String(header.length) });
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
api('session')
  .then(enter)
  .catch((e) => msg(e.message));
