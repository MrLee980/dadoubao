import { reactive } from 'vue';
export const auth = reactive({ user: null, ready: false, csrf: '', first: false });
export async function api(url, body, headers = {}, binary = false, signal) {
  const res = await fetch('/api/' + url, {
    signal,
    method: body === undefined ? 'GET' : 'POST',
    headers: { 'X-CSRFToken': auth.csrf, 'Content-Type': 'application/json', ...headers },
    body: body instanceof Blob ? body : JSON.stringify(body),
  });
  if (res.status === 401) location.reload();
  if (binary && res.ok) return res;
  const data = await res.json().catch(() => ({ error: '服务暂不可用，请稍后再试' }));
  if (!res.ok) throw Error(data.error);
  if (data.csrf) Object.assign(auth, data);
  return data;
}
export function size(n) {
  const i = Math.min(4, Math.floor(Math.log(Math.max(1, n)) / Math.log(1024)));
  return (n / 1024 ** i).toFixed(i ? 1 : 0) + ' ' + ['B', 'KB', 'MB', 'GB', 'TB'][i];
}
// Use upload progress events to distinguish browser transfer from server confirmation.
function transfer(url, blob, digest, update, signal) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    let timer;
    const reset = () => {
      clearTimeout(timer);
      timer = setTimeout(() => xhr.abort(), 90000);
    };
    xhr.open('POST', '/api/' + url);
    xhr.responseType = 'json';
    xhr.setRequestHeader('X-CSRFToken', auth.csrf);
    xhr.setRequestHeader('Content-Type', 'application/octet-stream');
    xhr.setRequestHeader('X-Chunk-Hash', digest);
    xhr.upload.onprogress = (event) => {
      reset();
      update(event.loaded);
    };
    xhr.onload = () => {
      if (xhr.status === 401) location.reload();
      if (xhr.status === 200 && xhr.response) resolve();
      else
        reject(
          Error(
            xhr.response?.error ||
              (xhr.status === 413
                ? '网关拒绝此分片，请检查上传大小限制'
                : '分片提交失败，HTTP ' + xhr.status + '，请重试'),
          ),
        );
    };
    xhr.onerror = () => reject(Error('网络连接中断，请检查网络并重试'));
    xhr.onabort = () =>
      reject(Error(signal.cancel ? '上传已取消' : '连续 90 秒没有传输进度或服务器确认，请重试'));
    xhr.onloadend = () => {
      clearTimeout(timer);
      signal.stop = null;
    };
    signal.stop = () => xhr.abort();
    reset();
    xhr.send(blob);
  });
}
async function uploadControl(route, body, stage) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 45000);
  try {
    return await api(route, body, {}, false, controller.signal);
  } catch (e) {
    if (controller.signal.aborted) throw Error(stage + '超时，请检查网络或 NAS 状态后重试');
    if (e instanceof TypeError) throw Error(stage + '时网络连接中断，请重试');
    throw e;
  } finally {
    clearTimeout(timer);
  }
}
async function hash(blob) {
  let timer;
  try {
    const bytes = await Promise.race([
      blob.arrayBuffer(),
      new Promise((_, reject) => {
        timer = setTimeout(() => reject(Error('读取本地文件超时，请确认文件已完整下载到本机')), 90000);
      }),
    ]);
    const digest = await crypto.subtle.digest('SHA-256', bytes);
    return Array.from(new Uint8Array(digest), (x) => x.toString(16).padStart(2, '0')).join('');
  } finally {
    clearTimeout(timer);
  }
}
// If a finish response is lost, retrying the same selection must not duplicate it.
const pendingFinish = new WeakMap();
export async function send(file, meta, progress, signal) {
  const info = { name: file.name, size: file.size, directory: meta.directory, categoryId: meta.categoryId };
  progress(0, '正在创建上传任务');
  let task = await uploadControl('upload', { ...info, previousKey: pendingFinish.get(file) }, '创建上传任务');
  pendingFinish.delete(file);
  if (task.complete) return;
  const part = (i) => file.slice(i * task.chunk, (i + 1) * task.chunk);
  const total = Math.ceil(file.size / task.chunk);
  const check = () => {
    if (signal.cancel) throw Error('上传已取消');
  };
  try {
    for (let i = 0; i < task.hashes.length; i++) {
      check();
      progress(i * task.chunk, '正在校验续传分片 ' + (i + 1) + '/' + total);
      if ((await hash(part(i))) !== task.hashes[i]) {
        check();
        progress(0, '分片内容或大小有变，正在重新创建任务');
        task = await uploadControl('upload', { ...info, restart: true }, '重建任务');
        break;
      }
    }
    for (let i = task.hashes.length; i < total; i++) {
      check();
      const chunk = part(i);
      const label = '第 ' + (i + 1) + '/' + total + ' 片';
      const start = i * task.chunk;
      progress(start, '读取并校验 · ' + label);
      const digest = await hash(chunk);
      const limit = task.transport || task.chunk;
      const split = chunk.size > limit;
      for (let offset = 0; offset < chunk.size; offset += limit) {
        check();
        const body = chunk.slice(offset, offset + limit);
        const piece = split ? '?piece=' + offset / limit : '';
        const status = label + (split ? ' · 兼容传输 ' + (1 + offset / limit) + '/2' : '');
        const update = (loaded) =>
          progress(
            start + offset + loaded,
            (loaded === body.size ? '等待服务器确认' : '正在传输') + ' · ' + status,
          );
        update(0);
        await transfer('upload/' + task.key + '/' + i + piece, body, digest, update, signal);
      }
    }
    check();
  } catch (e) {
    if (signal.cancel) {
      await uploadControl('upload/' + task.key + '/finish', { cancel: true }, '取消上传');
      throw Error('上传已取消');
    }
    throw e;
  }
  progress(file.size, '正在保存档案与权限');
  pendingFinish.set(file, task.key);
  await uploadControl('upload/' + task.key + '/finish', meta, '保存档案');
  pendingFinish.delete(file);
}
