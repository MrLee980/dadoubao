<script setup>
import { ref, onMounted, onBeforeUnmount, shallowReactive } from 'vue';
import {
  ArrowLeft,
  History,
  FileDown,
  FileUp,
  CloudCheck,
  Users,
  Archive,
  RefreshCw,
  X,
  Check,
} from 'lucide-vue-next';
import * as Y from 'yjs';
import Quill from 'quill';
import { QuillBinding } from 'y-quill';
import 'quill/dist/quill.snow.css';
import { api } from './api';
const props = defineProps({ item: Object });
const emit = defineEmits(['exit', 'notice', 'archive']);
const item = props.item,
  sheet = item.kind === 'sheet',
  base = 'cloud/' + item.id + '/';
const ready = ref(false),
  editor = ref(null),
  error = ref(''),
  saving = ref(false),
  peers = ref([]),
  versions = ref(null),
  active = ref(''),
  editing = ref(''),
  file = ref(null);
const doc = new Y.Doc(),
  cells = doc.getMap('cells'),
  text = doc.getText('body'),
  values = shallowReactive({});
const columns = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split(''),
  rows = 200;
const origin = 'remote';
let queue = [],
  timer,
  current,
  epoch,
  sequence,
  stopped = false,
  binding,
  quill;
const encode = (b) => {
  let s = '';
  for (let i = 0; i < b.length; i += 8192) s += String.fromCharCode(...b.subarray(i, i + 8192));
  return btoa(s);
};
const decode = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
function schedule(ms) {
  clearTimeout(timer);
  if (!stopped) timer = setTimeout(sync, ms);
}
doc.on('update', (update, source) => {
  if (source === origin) return;
  queue.push(update);
  saving.value = true;
  if (queue.length === 1) schedule(240);
});
cells.observe((ev) => {
  for (const k of ev.keysChanged) values[k] = cells.get(k) ?? '';
});
function sync() {
  if (current) return current;
  if (stopped) return;
  current = (async () => {
    const count = queue.length;
    try {
      const data = await api(base + 'sync', {
        epoch,
        sequence,
        vector: encode(Y.encodeStateVector(doc)),
        update: count ? encode(Y.mergeUpdates(queue.slice(0, count))) : null,
      });
      if (stopped) return;
      if (data.delta) Y.applyUpdate(doc, decode(data.delta), origin);
      epoch = data.epoch;
      sequence = data.sequence;
      peers.value = data.peers;
      queue.splice(0, count);
      saving.value = !!queue.length;
      error.value = '';
      if (!ready.value) {
        if (!sheet) {
          quill = new Quill(editor.value, {
            theme: 'snow',
            placeholder: '开始输入，与同事共同编辑…',
            formats: ['bold', 'italic', 'underline', 'header', 'list', 'align'],
            modules: {
              history: { userOnly: true },
              toolbar: [
                [{ header: [1, 2, 3, false] }],
                ['bold', 'italic', 'underline'],
                [{ list: 'ordered' }, { list: 'bullet' }],
                [{ align: [] }],
                ['clean'],
              ],
            },
          });
          binding = new QuillBinding(text, quill);
        }
        ready.value = true;
      }
    } catch (e) {
      error.value = e.message;
    } finally {
      current = null;
      schedule(error.value ? 3000 : queue.length ? 160 : 950);
    }
  })();
  return current;
}
async function flush() {
  await sync();
  if (!error.value && queue.length) await sync();
  return !error.value && !queue.length;
}
async function back() {
  if (!saving.value || (await flush()) || confirm('有更改尚未同步，离开将丢失这些更改。确认离开？'))
    emit('exit');
}
function warn(e) {
  if (queue.length) {
    e.preventDefault();
    e.returnValue = true;
  }
}
onMounted(() => {
  window.addEventListener('beforeunload', warn);
  sync();
});
onBeforeUnmount(() => {
  stopped = true;
  clearTimeout(timer);
  binding?.destroy();
  doc.destroy();
  window.removeEventListener('beforeunload', warn);
});
function value(k) {
  const s = values[k] || '';
  const m = /^=SUM\(([A-Z])(\d{1,3}):([A-Z])(\d{1,3})\)$/i.exec(s);
  if (!m) return s;
  let total = 0;
  for (let x = columns.indexOf(m[1].toUpperCase()); x <= columns.indexOf(m[3].toUpperCase()); x++) {
    for (let y = Number(m[2]); y <= Math.min(rows, Number(m[4])); y++) {
      const cell = columns[x] + y;
      if (cell === k) return '#循环引用';
      total += Number(values[cell]) || 0;
    }
  }
  return String(Number(total.toFixed(10)));
}
function blurCell() {
  if (active.value && editing.value !== (values[active.value] || ''))
    emit('notice', '另一位同事更新了此单元格，请确认最新内容');
  active.value = '';
}
function set(k, v) {
  if (v) cells.set(k, v);
  else cells.delete(k);
}
function paste(e, x, y) {
  const block = e.clipboardData.getData('text/plain');
  if (!/[\t\n]/.test(block)) return;
  e.preventDefault();
  const table = block
    .replace(/\r/g, '')
    .replace(/\n$/, '')
    .split('\n')
    .map((line) => line.split('\t'));
  if (y + table.length - 1 > rows || table.some((r) => r.length + x > 26) || block.length > 140000)
    return emit('notice', '粘贴范围超出限制，请分批粘贴');
  doc.transact(() => table.forEach((row, j) => row.forEach((v, i) => set(columns[x + i] + (y + j), v))));
  editing.value = values[active.value] || '';
}
function move(e, x, y) {
  if (!e.isComposing && e.key === 'Enter') {
    e.preventDefault();
    document.getElementById(columns[x] + (y + 1))?.focus();
  }
}
async function history(opts = {}) {
  try {
    if (!(await flush())) return;
    if (opts.restore && !confirm('回退将替换当前稿，其他在线成员需重新打开。确认回退？')) return;
    const d = await api(base + 'versions', opts);
    if (opts.restore) {
      emit('notice', '版本已恢复，请重新打开');
      emit('exit');
    } else versions.value = d.versions;
  } catch (e) {
    emit('notice', e.message);
  }
}
async function archive() {
  if (!(await flush())) return;
  try {
    const res = await api(base + 'export', undefined, {}, true);
    const data = await res.blob();
    const name = item.title.replace(/[\\/]/g, '-') + (sheet ? '.xlsx' : '.docx');
    emit('archive', new File([data], name));
  } catch (e) {
    emit('notice', e.message);
  }
}
async function download() {
  if (await flush()) location.assign('/api/' + base + 'export');
}
async function importFile(e) {
  const f = e.target.files[0];
  e.target.value = '';
  if (!f) return;
  if (f.size > 8 * 1024 ** 2) return emit('notice', '导入上限为 8 MiB');
  if (
    !confirm(
      sheet
        ? '导入首个工作表的值（最多 200 行、26 列），不保留样式和公式。将覆盖同位置的单元格。'
        : '仅追加导入文档正文段落，不含图片、表格和样式。',
    )
  )
    return;
  try {
    const { content } = await api(base + 'extract', f, { 'Content-Type': 'application/octet-stream' });
    if (sheet) doc.transact(() => Object.entries(content).forEach(([k, v]) => set(k, v)));
    else
      quill.insertText(
        Math.max(0, quill.getLength() - 1),
        (quill.getLength() > 1 ? '\n' : '') + content,
        'user',
      );
  } catch (e) {
    emit('notice', e.message);
  }
}
</script>
<template>
  <div class="editor">
    <header>
      <button @click="back" class="icon" title="返回"><ArrowLeft /></button><b>{{ item.title }}</b>
      <small
        ><RefreshCw v-if="saving" /><CloudCheck v-else />{{
          error ? '同步异常' : !ready ? '正在加载' : saving ? '正在同步' : '已同步'
        }}</small
      >
      <div class="grow"></div>
      <span class="peers" :title="peers.join('、')"><Users />{{ peers.length }} 人在线</span>
      <button v-if="item.manage" :disabled="!ready" @click="history()"><History />版本</button>
      <button :disabled="!ready" @click="file.click()"><FileUp />导入</button>
      <input hidden type="file" ref="file" :accept="sheet ? '.xlsx' : '.docx'" @change="importFile" />
      <button :disabled="!ready" @click="archive"><Archive />转为档案</button>
      <button :disabled="!ready" @click="download" class="primary">
        <FileDown />导出 {{ sheet ? 'XLSX' : 'DOCX' }}
      </button>
    </header>
    <p v-if="error" class="error">{{ error }} · 正在重试，未同步前请勿关闭页面。</p>
    <template v-if="sheet">
      <div class="formula">
        <b>{{ active || '单元格' }}</b><i>ƒx</i
        >{{
          active ? editing : '可粘贴 Excel 区域，支持 =SUM(A1:A10) 对数字求和。相同单元格建议由一人编辑。'
        }}
      </div>
      <div class="sheet" v-if="ready">
        <table>
          <thead>
            <tr>
              <th></th>
              <th v-for="c in columns">{{ c }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="y in rows" :key="y">
              <th>{{ y }}</th>
              <td v-for="(c, x) in columns" :key="c">
                <input
                  :id="c + y"
                  :aria-label="c + y"
                  :value="active === c + y ? editing : value(c + y)"
                  maxlength="4096"
                  @focus="
                    active = c + y;
                    editing = values[c + y] || '';
                  "
                  @blur="blurCell"
                  @input="
                    editing = $event.target.value;
                    set(c + y, editing);
                  "
                  @keydown="move($event, x, y)"
                  @paste="paste($event, x, y)"
                />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
    <div v-else class="quillbox" v-show="ready"><div ref="editor"></div></div>
    <div class="overlay" v-if="versions" @click.self="versions = null">
      <section class="modal">
        <div class="modalhead row">
          <h2>版本记录</h2>
          <div class="grow"></div>
          <button class="icon" @click="versions = null"><X /></button>
        </div>
        <div class="body stack">
          <small>自动保留编辑前的快照，最多保留 50 个版本。</small
          ><button @click="history({ save: true })"><Check />保存当前版本</button>
          <div class="row" v-for="v in versions">
            {{ v.time }} · {{ v.actor }}
            <div class="grow"></div>
            <button @click="history({ restore: v.id })">恢复</button>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>
