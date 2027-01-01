export const joinPath = (...parts) => parts.filter(Boolean).join('/');
export const fileTitle = (name) => name.replace(/\.[^.]+$/, '').trim() || name;
const invalidPart = (s) => /[\\\p{C}\p{Z}]/u.test(s.replaceAll(' ', ''));
const previewable = (name) =>
  /\.(pdf|png|jpg|jpeg|webp|docx|xlsx|pptx|txt|csv|md)$/i.test(name) && name.lastIndexOf('.') > 0;

export function planUpload(files, form, folder, skipUnsupported) {
  const jobs = [],
    skipped = [];
  let bytes = 0,
    unsupported = 0,
    problem = '';
  const root = folder ? form.title.trim() : '';
  const parent = (form.directory || '').trim();
  const destination = joinPath(parent, root);
  if (folder && (!root || root.includes('/'))) problem = '请填写单级项目文件夹名';
  for (const file of files) {
    const parts = folder ? file.webkitRelativePath.split('/') : [file.name];
    const directory = joinPath(destination, ...parts.slice(1, -1));
    const name = file.name.trim();
    const path = joinPath(directory, file.name);
    const hidden =
      parts.some((p) => p.startsWith('.')) || /^(~\$|thumbs\.db$|desktop\.ini$)/i.test(file.name);
    if (folder && (hidden || !file.size)) {
      skipped.push({ path, reason: hidden ? '隐藏或临时文件' : '空文件' });
      continue;
    }
    const supported = previewable(name);
    if (!supported) {
      unsupported++;
      if (folder && !form.downloadable && skipUnsupported) {
        skipped.push({ path, reason: '无法预览' });
        continue;
      }
    }
    if (
      directory &&
      directory
        .split('/')
        .some((s) => !s.trim() || ['.', '..'].includes(s) || s.includes(':') || invalidPart(s))
    )
      problem ||= '请检查文件夹名称和分隔符 · ' + directory;
    if (!name || invalidPart(file.name)) problem ||= '请修改文件名 · ' + path;
    if ([...path].length > 200) problem ||= '路径含文件名超过 200 字，请缩短 · ' + path;
    if (!file.size || file.size > 20 * 1024 ** 3) problem ||= '单个文件须为 1 字节至 20 GB · ' + path;
    bytes += file.size;
    jobs.push({ file, directory, path, supported });
  }
  if (files.length && !jobs.length) problem ||= '没有可归档的文件，请检查跳过的项目';
  if (unsupported && !form.downloadable && !(folder && skipUnsupported))
    problem ||= folder
      ? '请跳过无法预览的文件，或确认可以分享原件后勾选允许下载'
      : '此格式不支持预览，请允许下载或转为 PDF';
  return { jobs, skipped, bytes, unsupported, problem, destination };
}
