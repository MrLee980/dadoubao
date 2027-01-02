<script setup>
import { ref, shallowRef, computed, onMounted, watch, defineAsyncComponent } from 'vue';
import {
  Files,
  Star,
  History,
  UploadCloud,
  Trash2,
  Users,
  ScrollText,
  RefreshCw,
  ChevronRight,
  ChevronDown,
  ShieldCheck,
  Search,
  LayoutGrid,
  List,
  Plus,
  FolderOpen,
  FolderUp,
  FolderClosed,
  FolderCog,
  PanelLeft,
  HardDrive,
  ArrowUpDown,
  Download,
  Share2,
  Pencil,
  RotateCcw,
  X,
  Eye,
  LogOut,
  LockKeyhole,
  FilePlus2,
  ArrowLeft,
  ArrowRight,
  Cloud,
  Table2,
  Building2,
  UserRoundPlus,
  CloudUpload,
} from 'lucide-vue-next';
import { auth, api, size, send } from './api';
import { joinPath, fileTitle, planUpload } from './projects';
import Folder from './Folder.vue';
import Categories from './Categories.vue';
import Doc from './Doc.vue';
const Editor = defineAsyncComponent(() => import('./Editor.vue'));
const me = computed(() => auth.user);
const view = ref('all'),
  q = ref(''),
  cat = ref(''),
  directory = ref(''),
  dept = ref(''),
  order = ref('new'),
  page = ref(1),
  grid = ref(false),
  sidebar = ref(false);
const defaultNav = [
  ['all', '全部档案', Files],
  ['cloud', '协作文档', Cloud],
  ['star', '我的收藏', Star],
  ['recent', '最近查看', History],
  ['mine', '我的上传', UploadCloud],
  ['trash', '回收站', Trash2],
];
const adminNav = [
  ['users', '员工与部门', Users],
  ['logs', '操作日志', ScrollText],
  ['maintenance', '系统升级', RefreshCw],
];
const heading = computed(() => [...defaultNav, ...adminNav].find((n) => n[0] === view.value)?.[1]);
const records = computed(() => !['cloud', 'users', 'logs'].includes(view.value));
const categories = ref([]),
  expanded = ref(false);
const cards = computed(() => categories.value.filter((c) => c.id || c.count || cat.value === 0));
const displayed = computed(() => (expanded.value ? cards.value : cards.value.slice(0, 5)));
const selectedName = computed(() => categories.value.find((c) => c.id === cat.value)?.name);
function tagColor(id) {
  return 'c' + (id ? (id - 1) % 5 : 4);
}
function updateCategories(items, body) {
  if (body.action === 'delete' && cat.value === body.id) selectCategory(body.target ?? '');
  categories.value = [...items, { id: 0, name: '未分类' }].map((item) => ({
    ...item,
    count: categories.value.find((c) => c.id === item.id)?.count || 0,
  }));
  if (body.action === 'create') expanded.value = true;
  load().catch((e) => say(e.message));
}
const data = ref({ rows: [] }),
  dir = ref({ depts: [], users: [] }),
  disk = ref(null),
  toast = ref(''),
  error = ref(''),
  busy = ref(false);
const registering = ref(false),
  submitted = ref(false);
const login = ref({}),
  challenge = ref(false),
  rememberPwd = ref(true),
  autoLogin = ref(true),
  popup = ref(''),
  form = ref({}),
  selected = ref(null),
  work = ref(null);
const progress = ref(''),
  percent = ref(0),
  signal = ref({}),
  image = ref(''),
  pg = ref(1),
  pages = ref(1),
  shareFile = ref(null),
  previewError = ref(''),
  loading = ref(false);
let timer,
  seq = 0,
  delay,
  previewSeq = 0;
function say(s) {
  toast.value = s;
  clearTimeout(timer);
  timer = setTimeout(() => (toast.value = ''), 3400);
}
const CRED_KEY = 'ddb_saved_login';
function readSaved() {
  try {
    const raw = localStorage.getItem(CRED_KEY);
    if (!raw) return null;
    const data = JSON.parse(decodeURIComponent(escape(atob(raw))));
    return data && typeof data === 'object' ? data : null;
  } catch {
    return null;
  }
}
function writeSaved(data) {
  try {
    if (!data) localStorage.removeItem(CRED_KEY);
    else localStorage.setItem(CRED_KEY, btoa(unescape(encodeURIComponent(JSON.stringify(data)))));
  } catch {
    /* 本地存储不可用时忽略，不影响正常登录 */
  }
}
function saveLogin() {
  if (!rememberPwd.value) {
    writeSaved(null);
    return;
  }
  writeSaved({
    login: login.value.login || '',
    password: login.value.password || '',
    remember: true,
    auto: autoLogin.value,
  });
}
watch(autoLogin, (v) => {
  if (v) rememberPwd.value = true;
});
watch(rememberPwd, (v) => {
  if (!v) autoLogin.value = false;
});
async function run(fn) {
  if (busy.value) return;
  busy.value = true;
  error.value = '';
  try {
    await fn();
  } catch (e) {
    error.value = e.message;
    if (me.value && !popup.value) say(e.message);
  } finally {
    busy.value = false;
  }
}
async function load() {
  if (!me.value || me.value.temporary || view.value === 'users') return;
  const id = ++seq;
  const args = new URLSearchParams({
    view: view.value,
    q: q.value,
    categoryId: cat.value,
    dept: dept.value,
    order: order.value,
    page: page.value,
  });
  if (['all', 'mine'].includes(view.value)) args.set('directory', directory.value);
  const d = await api((records.value ? 'records' : view.value) + '?' + args);
  if (id !== seq) return;
  if (d.categories) categories.value = d.categories;
  data.value = d;
  page.value = d.page;
  if (d.disk) disk.value = d.disk;
}
async function init() {
  if (me.value?.temporary) {
    open('安全设置');
    return;
  }
  if (me.value) {
    dir.value = await api('directory');
    await load();
  }
}
onMounted(() =>
  run(async () => {
    const saved = readSaved();
    if (saved) {
      login.value.login = saved.login || '';
      login.value.password = saved.password || '';
      rememberPwd.value = saved.remember !== false;
      autoLogin.value = saved.auto === true;
    }
    await api('session');
    registering.value = auth.first;
    auth.ready = true;
    await init();
    if (!auth.user && !registering.value && !challenge.value && autoLogin.value && login.value.login && login.value.password) {
      await silentLogin();
    }
  }),
);
async function silentLogin() {
  try {
    const d = await api('login', {
      login: login.value.login,
      password: login.value.password,
      remember: autoLogin.value,
    });
    if (d.challenge) {
      challenge.value = true;
      return;
    }
    if (d.pending) return;
    saveLogin();
    login.value = {};
    await init();
  } catch (e) {
    // 自动登录失败（如密码已改）：停用自动登录，保留回填的账号密码，避免反复重试触发限流
    autoLogin.value = false;
    const saved = readSaved();
    if (saved) {
      saved.auto = false;
      writeSaved(saved);
    }
    error.value = e.message || '';
  }
}
function switchMode() {
  submitted.value = false;
  registering.value = !challenge.value && !registering.value;
  challenge.value = false;
  login.value = {};
  error.value = '';
  if (!registering.value) {
    const saved = readSaved();
    if (saved) login.value = { login: saved.login || '', password: saved.password || '' };
  }
}
function enter() {
  run(async () => {
    submitted.value = false;
    const d = await api(registering.value ? 'register' : 'login', {
      ...login.value,
      remember: autoLogin.value,
    });
    if (d.pending) {
      login.value = { login: login.value.login };
      submitted.value = true;
      registering.value = false;
      auth.first = false;
      return;
    }
    if (d.challenge) {
      challenge.value = true;
      return;
    }
    saveLogin();
    login.value = {};
    await init();
  });
}
async function quit() {
  await api('logout', {});
  const saved = readSaved();
  if (saved) {
    saved.auto = false;
    writeSaved(saved);
  }
  location.reload();
}
const crumbs = computed(() => (directory.value ? directory.value.split('/') : []));
function browse(category, path = '') {
  cat.value = category;
  directory.value = path;
  q.value = '';
  page.value = 1;
  data.value = { rows: [] };
  seq++;
  load().catch((e) => say(e.message));
}
function selectCategory(id) {
  directory.value = '';
  cat.value = id;
}
function go(v, category = '', path = '') {
  if (v === 'maintenance' && me.value.admin) return location.assign('/maintenance/');
  sidebar.value = false;
  expanded.value = false;
  view.value = v;
  if (v === 'users')
    api('directory')
      .then((result) => (dir.value = result))
      .catch((e) => say(e.message));
  dept.value = q.value = '';
  cat.value = category;
  directory.value = path;
  page.value = 1;
  order.value = 'new';
  data.value = { rows: [] };
  seq++;
  load().catch((e) => say(e.message));
}
watch([q, dept, cat, order], () => {
  clearTimeout(delay);
  page.value = 1;
  delay = setTimeout(() => load().catch((e) => say(e.message)), 180);
});
function turn(i) {
  page.value += i;
  load().catch((e) => say(e.message));
}
function open(label, value = {}) {
  popup.value = label;
  error.value = '';
  form.value = structuredClone(JSON.parse(JSON.stringify(value)));
}
function close() {
  if (me.value?.temporary) return;
  popup.value = '';
  error.value = '';
  form.value = {};
  pickedFiles.value = [];
  completed.value = 0;
  skipUnsupported.value = false;
  shareFile.value = null;
  progress.value = '';
  percent.value = 0;
  previewSeq++;
  if (image.value) URL.revokeObjectURL(image.value);
  image.value = '';
  previewError.value = '';
}
function manage(action, user = {}) {
  const names = {
    department: '新增部门',
    approve: '批准注册',
    reject: '拒绝注册',
    create: '新增员工',
    edit: '编辑员工',
    reset: '重置密码',
    toggle: user.active ? '停用账号' : '启用账号',
    delete: '删除员工',
    revoke: '撤销会话',
  };
  open(names[action], { ...user, action });
}
function saveUser() {
  run(async () => {
    const action = form.value.action;
    await api('manage', form.value);
    dir.value = await api('directory');
    close();
    say(
      action === 'approve' ? '注册已批准，员工可以登录' : action === 'reject' ? '已拒绝注册申请' : '已更新',
    );
  });
}
function security(action) {
  run(async () => {
    const d = await api('security', { ...form.value, action });
    if (d.qr) {
      Object.assign(form.value, d);
      return;
    }
    close();
    await init();
    say('安全设置已更新，其他会话已撤销');
  });
}
const users = computed(() =>
  dir.value.users.filter(
    (u) =>
      (!dept.value || u.dept == dept.value) && [u.name, u.login, u.department].join(' ').includes(q.value),
  ),
);
const batch = computed(() => popup.value === '上传文件夹');
const pickedFiles = shallowRef([]);
const skipUnsupported = ref(false);
const completed = ref(0);
const plan = computed(() => planUpload(pickedFiles.value, form.value, batch.value, skipUnsupported.value));
function edit(f, folder = false) {
  if (folder && !('webkitdirectory' in document.createElement('input'))) {
    say('此浏览器不支持选择文件夹，请使用电脑版 Chrome 或 Edge');
    return;
  }
  open(
    f ? '编辑档案' : folder ? '上传文件夹' : '上传归档',
    f || {
      title: '',
      directory: directory.value,
      categoryId: cat.value === '' ? 0 : cat.value,
      departments: [],
      employees: [],
      watermark: true,
      downloadable: false,
    },
  );
}
function pick(files) {
  if (!files.length) return;
  error.value = '';
  pickedFiles.value = [];
  skipUnsupported.value = false;
  if (batch.value && !files[0].webkitRelativePath?.includes('/')) {
    error.value = '未读取到目录层级，请使用电脑版浏览器选择整个文件夹';
    return;
  }
  pickedFiles.value = batch.value ? Array.from(files) : [files[0]];
  form.value.title = batch.value ? files[0].webkitRelativePath.split('/')[0] : fileTitle(files[0].name);
}
function saveFile() {
  run(async () => {
    const d = form.value;
    if (d.id) {
      await api('records/' + d.id, { ...d, action: 'edit', directory: (d.directory || '').trim() });
      close();
      say('档案已更新');
      await load();
      return;
    }
    if (!pickedFiles.value.length) throw Error(batch.value ? '请选择项目文件夹' : '请选择需要上传的文件');
    const { jobs, bytes, problem, destination } = plan.value;
    if (problem) throw Error(problem);
    if (!crypto.subtle) throw Error('请使用 HTTPS 域名或本机 localhost 访问，才能进行分片校验');
    signal.value = {};
    let sent = jobs.slice(0, completed.value).reduce((sum, j) => sum + j.file.size, 0);
    try {
      for (let i = completed.value; i < jobs.length; i++) {
        const { file, directory, path } = jobs[i];
        const meta = { ...d, directory, title: batch.value ? fileTitle(file.name) : d.title };
        const update = (n, stage) => {
          percent.value = Math.floor(((sent + n) / bytes) * 1000) / 10;
          const prefix = batch.value ? '文件 ' + (i + 1) + '/' + jobs.length + ' · ' : '';
          progress.value =
            prefix +
            path +
            ' · ' +
            stage +
            ' · ' +
            size(sent + n) +
            ' / ' +
            size(bytes) +
            ' · ' +
            percent.value +
            '%';
        };
        await send(file, meta, update, signal.value);
        sent += file.size;
        completed.value++;
        if (signal.value.cancel && completed.value < jobs.length) throw Error('上传已取消');
      }
    } catch (e) {
      if (completed.value) await load().catch(() => {});
      throw Error(
        batch.value ? e.message + '。已归档 ' + completed.value + ' 份，继续时仅提交剩余文件。' : e.message,
      );
    } finally {
      progress.value = '';
    }
    const message = batch.value ? '已归档 ' + jobs.length + ' 份文件' : '归档成功';
    close();
    say(message);
    go('all', d.categoryId, destination);
  });
}
function change(f, action) {
  run(async () => {
    await api('records/' + f.id, { action });
    close();
    await load();
    if (action !== 'star') say(action === 'restore' ? '档案已恢复' : '已移入回收站');
  });
}
async function preview(p) {
  const f = selected.value,
    id = ++previewSeq;
  pg.value = p;
  loading.value = true;
  previewError.value = '';
  if (image.value) URL.revokeObjectURL(image.value);
  image.value = '';
  try {
    const res = await api('records/' + f.id + '/preview/' + p, undefined, {}, true);
    const blob = await res.blob();
    if (id === previewSeq) {
      image.value = URL.createObjectURL(blob);
      pages.value = Number(res.headers.get('X-Pages'));
    }
  } catch (e) {
    if (id === previewSeq) previewError.value = e.message;
  } finally {
    if (id === previewSeq) loading.value = false;
  }
}
function show(f) {
  selected.value = f;
  pages.value = pg.value = 1;
  open('档案详情');
  if (f.preview) preview(1);
  else {
    loading.value = false;
    previewError.value = '此格式暂不支持在线预览';
    api('records/' + f.id, { action: 'view' }).catch((e) => say(e.message));
  }
}
function share(f) {
  run(async () => {
    if (!shareFile.value) {
      if (!navigator.canShare || f.size > 100 * 1024 ** 2)
        throw Error('当前设备不支持直接分享此文件，请下载后通过微信或 QQ 发送');
      const res = await api('records/' + f.id + '/download?share=1', undefined, {}, true);
      const mime = {
        pdf: 'application/pdf',
        jpg: 'image/jpeg',
        jpeg: 'image/jpeg',
        png: 'image/png',
        txt: 'text/plain',
        docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        pptx: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
      }[f.name.split('.').pop().toLowerCase()];
      const file = new File([await res.blob()], f.name, { type: mime || 'application/octet-stream' });
      if (!navigator.canShare({ files: [file] })) throw Error('系统不支持分享此格式，请下载后发送');
      shareFile.value = file;
    }
    if (navigator.userActivation && !navigator.userActivation.isActive) return;
    try {
      await navigator.share({ files: [shareFile.value], title: f.title });
    } catch (e) {
      if (e.name !== 'AbortError') throw e;
    }
  });
}
function createWork(kind) {
  open('新建协作稿', { kind, categoryId: cat.value === '' ? 0 : cat.value, departments: [], employees: [] });
}
function saveWork() {
  run(async () => {
    const d = await api('cloud/save', form.value);
    close();
    await load();
    if (d.id) work.value = data.value.rows.find((v) => v.id === d.id) || d.work;
  });
}
function removeWork() {
  run(async () => {
    await api('cloud/' + form.value.id + '/delete', {});
    close();
    await load();
  });
}
function archiveWork(file) {
  const id = work.value.categoryId;
  work.value = null;
  go('all');
  edit();
  pick([file]);
  form.value.categoryId = id;
}
function exitEditor() {
  work.value = null;
  go('cloud');
}
const mode = computed(() => popup.value === '新建协作稿' || popup.value === '分类与权限');
const staff = computed(() => dir.value.users.filter((u) => u.active && u.id !== me.value.id));
</script>
<template>
  <div v-if="!auth.ready" class="splash">{{ error || '正在连接档案库…' }}</div>
  <div v-else-if="!me" class="login">
    <div class="intro">
      <div class="brand"><b class="logo"></b>大豆包</div>
      <div class="art">
        <div class="paper back"></div>
        <div class="paper"><b></b><i></i><i></i><i></i></div>
        <div class="cover"><ShieldCheck :size="64" /></div>
      </div>
      <h1>企业档案库</h1>
      <p>集中归档，按权限共享，协同编辑。</p>
    </div>
    <form @submit.prevent="enter" class="loginform">
      <h1>{{ challenge ? '双因素认证' : registering ? '注册大豆包' : '登录大豆包' }}</h1>
      <p v-if="challenge">输入身份验证器中的 6 位动态验证码。</p>
      <p v-else-if="registering">
        {{ auth.first ? '首个注册账号将成为管理员。' : '提交申请后，需管理员批准才能登录。' }}
      </p>
      <p v-else-if="submitted" role="status" class="pending-note">
        注册申请已提交，请等待管理员批准后再登录。
      </p>
      <p v-else>使用你的账号访问企业档案库。</p>
      <template v-if="!challenge">
        <div v-if="registering" class="pair">
          <label
            >姓名<input
              required
              maxlength="40"
              v-model.trim="login.name"
              pattern="[\p{Unified_Ideograph}〇]+"
              title="请只填写中文汉字"
              placeholder="中文姓名"
              autocomplete="name"
          /></label>
          <label
            >部门<input
              required
              maxlength="40"
              v-model.trim="login.department"
              pattern="[\p{Unified_Ideograph}〇]+"
              title="请只填写中文汉字"
              placeholder="中文部门名称"
              autocomplete="organization"
          /></label>
        </div>
        <label
          >账号<input
            required
            v-model="login.login"
            placeholder="请输入账号"
            autocomplete="username"
            autocapitalize="off"
            spellcheck="false"
        /></label>
        <label
          >密码<input
            type="password"
            required
            v-model="login.password"
            placeholder="请输入密码"
            :autocomplete="registering ? 'new-password' : 'current-password'"
        /></label>
      </template>
      <label v-else
        >动态验证码<input
          inputmode="numeric"
          maxlength="6"
          required
          v-model="login.otp"
          autocomplete="one-time-code"
      /></label>
      <div class="remember" v-if="!registering && !challenge">
        <label class="check"><input type="checkbox" v-model="rememberPwd" />记住密码</label>
        <label class="check"><input type="checkbox" v-model="autoLogin" />自动登录</label>
      </div>
      <p class="error" v-if="error">{{ error }}</p>
      <button class="primary" :disabled="busy">
        {{ registering ? (auth.first ? '注册管理员并登录' : '提交注册申请') : '登录' }} <ArrowRight />
      </button>
      <button class="switch-auth" :disabled="busy" type="button" @click="switchMode">
        {{ challenge ? '返回登录' : registering ? '已有账号，去登录' : '没有账号？立即注册' }}
      </button>
    </form>
  </div>
  <Editor v-else-if="work" :item="work" @exit="exitEditor" @archive="archiveWork" @notice="say" />
  <div v-else class="shell">
    <div class="veil" v-if="sidebar" @click="sidebar = false"></div>
    <aside :class="{ revealed: sidebar }">
      <div class="brand"><b class="logo"></b>大豆包</div>
      <section v-for="(group, i) in me.admin ? [defaultNav, adminNav] : [defaultNav]" :key="i">
        <small>{{ i ? '系统管理' : '工作空间' }}</small>
        <button v-for="[id, label, icon] in group" :key="id" :class="{ active: view === id }" @click="go(id)">
          <component :is="icon" />{{ label
          }}<span v-if="id === 'users' && dir.applications?.length" class="badge">{{
            dir.applications.length
          }}</span>
        </button>
      </section>
      <div class="storage" v-if="disk && me.admin">
        <b
          ><HardDrive />存储空间<small v-if="auth.version">v{{ auth.version }}</small></b
        ><progress :value="disk[0]" :max="disk[1]"></progress>{{ size(disk[0]) }} /
        {{ size(disk[1]) }}
      </div>
      <div class="storage" v-else>
        <b><ShieldCheck />内部访问</b>仅限授权员工使用
      </div>
    </aside>
    <main>
      <header>
        <button class="icon menu" @click="sidebar = true" aria-label="展开菜单"><PanelLeft /></button>
        <span class="crumb">企业档案库 <ChevronRight /></span><b>{{ heading }}</b>
        <div class="grow"></div>
        <button class="account" @click="open('安全设置')">
          <i class="avatar">{{ me.name[0] }}</i>{{ me.name }}<ChevronDown />
        </button>
        <button class="icon" @click="quit" title="退出登录"><LogOut /></button>
      </header>
      <div class="content">
        <div class="row heading">
          <h1>{{ heading }}</h1>
          <div class="grow"></div>
          <button
            v-if="me.admin && (records || view === 'cloud')"
            title="管理分类"
            aria-label="管理分类"
            class="category-button"
            @click="open('管理分类')"
          >
            <FolderCog /><span>管理分类</span>
          </button>
          <button @click="edit(null, true)" v-if="records && view !== 'trash'"><FolderUp />上传文件夹</button>
          <button class="primary" @click="edit()" v-if="records && view !== 'trash'">
            <CloudUpload />上传归档
          </button>
          <template v-if="view === 'users'"
            ><button @click="manage('department')"><Building2 />新增部门</button
            ><button class="primary" @click="manage('create')"><UserRoundPlus />新增员工</button></template
          >
          <template v-if="view === 'cloud'"
            ><button @click="createWork('sheet')"><Table2 />新建表格</button
            ><button class="primary" @click="createWork('doc')"><FilePlus2 />新建文档</button></template
          >
        </div>
        <section v-if="view === 'users'" class="panel approvals">
          <div class="row">
            <h2>注册审批</h2>
            <span class="tag">待审批 {{ dir.applications?.length || 0 }}</span>
            <div class="grow"></div>
            <button
              :disabled="busy"
              @click="
                run(async () => {
                  dir = await api('directory');
                })
              "
            >
              刷新申请
            </button>
          </div>
          <small v-if="!dir.applications?.length">暂无待审批的注册申请</small>
          <div class="application" v-for="a in dir.applications" :key="a.id">
            <div>
              <b>{{ a.name }}</b><small>{{ a.login }}</small>
            </div>
            <div>
              {{ a.department }}<small>{{ a.created }}</small>
            </div>
            <div class="row">
              <button class="red" @click="manage('reject', a)">拒绝</button>
              <button class="primary" @click="manage('approve', a)">批准</button>
            </div>
          </div>
        </section>
        <div v-if="(records || view === 'cloud') && cards.length" class="category-wrap">
          <div class="folders" :class="{ expanded }">
            <button
              v-for="c in displayed"
              :key="c.id"
              :title="c.name"
              :class="{ picked: c.id === cat }"
              @click="selectCategory(c.id === cat ? '' : c.id)"
            >
              <Folder :i="c.id ? (c.id - 1) % 5 : 4" />
              <div class="category-label">
                <span>{{ c.name }}</span><small
                  >{{ c.count }} 份{{ view === 'cloud' ? '协作稿' : '档案' }}</small
                >
              </div>
            </button>
          </div>
          <button v-if="cards.length > 5" class="expand-categories" @click="expanded = !expanded">
            {{ expanded ? '收起分类' : '全部 ' + cards.length + ' 个分类' }}<ChevronDown />
          </button>
        </div>
        <div class="panel">
          <div class="tools">
            <label class="search"
              ><Search /><input
                type="search"
                v-model.trim="q"
                :placeholder="
                  view === 'logs'
                    ? '搜索操作人、操作或对象'
                    : view === 'users'
                      ? '搜索员工或部门'
                      : view === 'cloud'
                        ? '搜索协作稿'
                        : directory
                          ? '搜索此文件夹及下级文件'
                          : '搜索档案、项目、备注或上传人'
                "
            /></label>
            <div class="grow"></div>
            <button v-if="cat !== ''" @click="selectCategory('')" class="tag filter-tag">
              <span>{{ selectedName || '分类已更新' }}</span><X />
            </button>
            <select v-if="records || view === 'users'" v-model="dept" aria-label="部门筛选">
              <option value="">全部部门</option>
              <option v-for="d in dir.depts" :value="d.id" :key="d.id">{{ d.name }}</option>
            </select>
            <label class="sort" v-if="records && view !== 'recent'"
              ><ArrowUpDown /><select v-model="order" aria-label="排序">
                <option value="new">最新上传</option>
                <option value="old">最早上传</option>
                <option value="title">按名称</option>
                <option value="size">按大小</option>
              </select></label
            >
            <div class="switch" v-if="records">
              <button title="列表" @click="grid = false" :class="{ on: !grid }"><List /></button
              ><button title="平铺" @click="grid = true" :class="{ on: grid }"><LayoutGrid /></button>
            </div>
          </div>
          <nav class="trail" v-if="directory" aria-label="项目路径">
            <button @click="browse('', '')">{{ heading }}</button>
            <ChevronRight /><button @click="browse(cat)">{{ selectedName }}</button>
            <template v-for="(part, i) in crumbs" :key="i">
              <ChevronRight /><button
                @click="browse(cat, crumbs.slice(0, i + 1).join('/'))"
                :aria-current="i === crumbs.length - 1 ? 'location' : undefined"
              >
                {{ part }}
              </button>
            </template>
          </nav>
          <div class="projects" v-if="records && data.directories?.length">
            <button
              v-for="group in data.directories"
              :key="group.categoryId + '/' + group.name"
              @click="browse(group.categoryId, joinPath(directory, group.name))"
            >
              <FolderClosed :size="28" />
              <span
                ><b :title="group.name">{{ group.name }}</b
                ><small>
                  {{ cat === '' ? categories.find((c) => c.id === group.categoryId)?.name + ' · ' : ''
                  }}{{ group.count }} 份档案
                </small></span
              ><ChevronRight />
            </button>
          </div>
          <div class="scroll" v-if="view === 'logs'">
            <table>
              <thead>
                <tr>
                  <th>时间</th>
                  <th>操作人</th>
                  <th>操作</th>
                  <th>对象与详情</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="a in data.rows" :key="a.id">
                  <td>{{ a.time }}</td>
                  <td>{{ a.actor }}</td>
                  <td>
                    <span class="tag">{{ a.action }}</span>
                  </td>
                  <td class="wrap">{{ a.target }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="scroll" v-else-if="view === 'users'">
            <table>
              <thead>
                <tr>
                  <th>员工 / 账号</th>
                  <th>部门</th>
                  <th>角色</th>
                  <th>双因素</th>
                  <th>状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="u in users" :key="u.id">
                  <td>
                    <b>{{ u.name }}</b><small class="account-id" :title="u.login">{{ u.login }}</small>
                  </td>
                  <td>{{ u.department }}</td>
                  <td>{{ u.admin ? '管理员' : '员工' }}</td>
                  <td>{{ u.otp ? '已启用' : '未启用' }}</td>
                  <td>
                    <span class="tag" :class="{ red: !u.active }">{{ u.active ? '正常' : '停用' }}</span>
                  </td>
                  <td>
                    <div class="actions" v-if="u.id !== me.id">
                      <button @click="manage('edit', u)">编辑</button
                      ><button @click="manage('revoke', u)">撤销会话</button
                      ><button @click="manage('reset', u)">重置密码</button
                      ><button @click="manage('toggle', u)">{{ u.active ? '停用' : '启用' }}</button
                      ><button class="red" @click="manage('delete', u)">删除</button>
                    </div>
                    <span v-else>当前账号</span>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="scroll cloud-table" v-else-if="view === 'cloud'">
            <table>
              <thead>
                <tr>
                  <th>协作稿名称</th>
                  <th>分类</th>
                  <th>创建人</th>
                  <th>最后更新</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="w in data.rows" :key="w.id">
                  <td>
                    <button class="file" @click="work = w">
                      <Doc :name="w.kind === 'sheet' ? 'a.xlsx' : 'a.docx'" />{{ w.title }}
                    </button>
                  </td>
                  <td>
                    <i :class="['tag', 'category-tag', tagColor(w.categoryId)]" :title="w.category">{{
                      w.category
                    }}</i>
                  </td>
                  <td>{{ w.author }}</td>
                  <td>{{ w.updated }}</td>
                  <td>
                    <div class="actions">
                      <button @click="work = w">打开编辑</button
                      ><template v-if="w.manage"
                        ><button @click="open('分类与权限', w)">分类与权限</button
                        ><button class="red" @click="open('删除协作稿', w)">删除</button></template
                      >
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-else :class="['records', { grid }]">
            <div class="columns" v-if="data.rows.length">
              <span>档案名称</span><span>分类</span><span>所属部门</span><span>上传人</span
              ><span>上传时间</span><span>操作</span>
            </div>
            <div class="entry" v-for="f in data.rows" :key="f.id">
              <button class="file" :disabled="view === 'trash'" @click="show(f)">
                <Doc :name="f.name" />
                <div>
                  <b :title="f.title">{{ f.title }}</b>
                  <small
                    v-if="f.directory && (q || !['all', 'mine'].includes(view))"
                    :title="f.directory"
                    class="location"
                    >{{ f.directory }}</small><small
                    >{{ size(f.size) }} <LockKeyhole v-if="!f.downloadable" :size="12" />
                    {{ !f.downloadable ? '仅预览' : '' }}</small
                  >
                </div>
              </button>
              <span
                ><i :class="['tag', 'category-tag', tagColor(f.categoryId)]" :title="f.category">{{
                  f.category
                }}</i></span
              ><span>{{ f.department }}</span
              ><span>{{ f.author }}</span
              ><span>{{ f.created.slice(0, 16) }}</span>
              <div v-if="view !== 'trash'" class="actions">
                <button class="icon" @click="change(f, 'star')" title="收藏">
                  <Star :class="{ favorite: f.star }" />
                </button>
                <a
                  class="icon"
                  v-if="f.downloadable"
                  :href="'/api/records/' + f.id + '/download'"
                  title="下载"
                  ><Download
                /></a>
                <button class="icon" @click="show(f)" title="查看详情"><Eye /></button>
                <button v-if="f.editable" class="icon" @click="edit(f)" title="编辑权限与信息">
                  <Pencil />
                </button>
              </div>
              <button v-else @click="change(f, 'restore')"><RotateCcw />恢复</button>
            </div>
          </div>
          <div
            class="empty"
            v-if="view === 'users' ? !users.length : !data.rows.length && !data.directories?.length"
          >
            <FolderOpen :size="44" /><b>{{
              q || dept || cat !== ''
                ? '没有匹配的结果'
                : {
                    cloud: '还没有协作稿',
                    star: '还没有收藏的档案',
                    recent: '暂无查阅记录',
                    trash: '回收站为空',
                    logs: '暂无操作日志',
                  }[view] || '还没有档案'
            }}</b>
            <span v-if="view === 'cloud'">新建文档或表格后，邀请同事一起编辑。</span>
            <button v-if="cat !== '' || q || dept" @click="directory = cat = q = dept = ''">清除筛选</button
            ><button v-else-if="['all', 'mine'].includes(view)" @click="edit()">
              <Plus />上传第一份档案
            </button>
          </div>
          <footer v-if="view !== 'users'">
            共 {{ data.count || 0 }} 条
            <div class="grow"></div>
            <button class="icon" :disabled="page <= 1" @click="turn(-1)"><ArrowLeft /></button>{{ page }} /
            {{ Math.max(1, Math.ceil(data.count / data.limit) || 1)
            }}<button class="icon" :disabled="page * data.limit >= data.count" @click="turn(1)">
              <ArrowRight />
            </button>
          </footer>
        </div>
      </div>
    </main>
  </div>
  <div v-if="popup" class="overlay" @click.self="!busy && close()">
    <section class="modal" :class="{ wide: popup === '档案详情' }">
      <div class="row modalhead">
        <h2>{{ popup }}</h2>
        <div class="grow"></div>
        <button class="icon" aria-label="关闭" :disabled="busy || me?.temporary" @click="close"><X /></button>
      </div>
      <div class="body">
        <Categories v-if="popup === '管理分类'" @changed="updateCategories" @pending="busy = $event" />
        <div v-else-if="popup === '档案详情'" class="detail">
          <div class="canvas">
            <div class="photo">
              <img v-if="image" :src="image" alt="档案预览" />
              <p v-else>{{ loading ? '正在生成预览…' : previewError }}</p>
            </div>
            <div class="row center" v-if="pages > 1">
              <button :disabled="pg <= 1 || loading" @click="preview(pg - 1)">上一页</button>{{ pg }} /
              {{ pages }}<button :disabled="pg >= pages || loading" @click="preview(pg + 1)">下一页</button>
            </div>
          </div>
          <div class="stack info">
            <Doc :name="selected.name" />
            <h2>{{ selected.title }}</h2>
            <button
              class="path-link"
              v-if="selected.directory"
              @click="
                close();
                go('all', selected.categoryId, selected.directory);
              "
            >
              <FolderOpen />{{ selected.directory }}
            </button>
            <span>{{ selected.name }} · {{ size(selected.size) }}</span
            ><span>{{ selected.category }} · {{ selected.department }}</span
            ><span>{{ selected.author }} · {{ selected.created }}</span>
            <p>{{ selected.note }}</p>
            <small v-if="/\.(docx|xlsx|pptx)$/i.test(selected.name)"
              >Office 文字预览，版式与图表请以原件为准。</small
            >
            <small v-if="selected.watermark">预览含个人水印，原件不带水印。</small>
            <template v-if="selected.downloadable"
              ><a class="primary" :href="'/api/records/' + selected.id + '/download'"><Download />下载原件</a
              ><button :disabled="busy" @click="share(selected)">
                <Share2 />{{ shareFile ? '打开系统分享' : '分享原件' }}
              </button></template
            >
            <span v-else class="tag"><LockKeyhole />仅预览，禁止下载和分享</span>
            <template v-if="selected.editable"
              ><button
                @click="
                  close();
                  edit(selected);
                "
              >
                <Pencil />编辑档案</button
              ><button
                class="red"
                @click="
                  close();
                  open('移入回收站', selected);
                "
              >
                <Trash2 />移入回收站
              </button></template
            >
          </div>
        </div>
        <form
          v-else-if="mode || batch || ['上传归档', '编辑档案'].includes(popup)"
          @submit.prevent="mode ? saveWork() : saveFile()"
        >
          <fieldset :disabled="busy || completed > 0" class="stack">
            <template v-if="batch">
              <label class="drop">
                <input type="file" webkitdirectory multiple @change="pick($event.target.files)" />
                <FolderUp :size="30" />
                {{ pickedFiles.length ? '重新选择文件夹' : '选择项目文件夹' }}
                <small>{{
                  pickedFiles.length
                    ? '将归档 ' +
                      plan.jobs.length +
                      ' 份 · ' +
                      size(plan.bytes) +
                      ' · 跳过 ' +
                      plan.skipped.length +
                      ' 份'
                    : '保留子目录和原文件名，空目录不会上传'
                }}</small>
              </label>
              <details v-if="pickedFiles.length" class="manifest">
                <summary>核对清单 · 共 {{ pickedFiles.length }} 份</summary>
                <div>
                  <small v-for="job in plan.jobs" :key="job.path"
                    >{{ job.path }} · {{ size(job.file.size) }}{{ job.supported ? '' : ' · 无法预览' }}</small
                  >
                  <small class="red" v-for="item in plan.skipped" :key="item.path"
                    >{{ item.path }} · 跳过（{{ item.reason }}）</small
                  >
                </div>
              </details>
              <small
                >同一分类下相同路径会合并显示，同名文件分别保留。隐藏文件、临时文件和空文件会跳过。</small
              >
            </template>
            <label
              v-if="popup === '上传归档'"
              class="drop"
              @dragover.prevent
              @drop.prevent="pick($event.dataTransfer.files)"
            >
              <input type="file" @change="pick($event.target.files)" /><CloudUpload :size="30" />{{
                pickedFiles[0]?.name || '点击选择或拖放文件至此'
              }}<small>{{
                pickedFiles.length ? size(pickedFiles[0].size) : '每片 16 MiB · 中断后重新选择相同文件可续传'
              }}</small>
            </label>
            <div class="pair">
              <label
                >{{
                  mode
                    ? form.kind === 'sheet'
                      ? '表格名称'
                      : '文档名称'
                    : batch
                      ? '项目文件夹名'
                      : '档案名称'
                }}<input :maxlength="mode ? 160 : 200" required v-model="form.title" placeholder="请输入名称"
              /></label>
              <label
                >{{ mode ? '协作分类' : '档案分类'
                }}<select v-model="form.categoryId" required>
                  <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
                </select></label
              >
            </div>
            <label v-if="!mode && (!batch || directory)"
              >{{ batch ? '上级目录' : '所在文件夹（可选）' }}
              <input
                v-model="form.directory"
                maxlength="200"
                placeholder="如 项目名称/合同，留空放在分类根目录"
              />
            </label>
            <label v-if="!mode"
              >{{ batch ? '统一备注' : '备注'
              }}<textarea
                maxlength="2000"
                v-model="form.note"
                placeholder="可填写编号、往来单位等信息"
              ></textarea>
            </label>
            <div class="row">
              <b>{{ mode ? '可协作范围' : '可查阅范围' }}</b>
              <div class="grow"></div>
              <label class="check"><input type="checkbox" v-model="form.everyone" />全体员工</label>
            </div>
            <small
              >{{
                mode
                  ? '协作者均可修改、复制和导出内容。'
                  : batch
                    ? '本批文件统一应用以下权限，可在归档后逐份调整。'
                    : '选中的部门或员工均可查阅。'
              }}留空时仅创建人和管理员可访问。</small
            >
            <div class="pair" v-if="!form.everyone">
              <div class="choices">
                <b>按部门</b
                ><label class="check" v-for="d in dir.depts"
                  ><input type="checkbox" :value="d.id" v-model="form.departments" />{{ d.name }}</label
                >
              </div>
              <div class="choices">
                <b>按员工</b><small v-if="!staff.length">暂无其他员工</small
                ><label class="check" v-for="u in staff"
                  ><input type="checkbox" :value="u.id" v-model="form.employees" />{{ u.name }} ·
                  {{ dir.depts.find((d) => d.id === u.dept)?.name }}</label
                >
              </div>
            </div>
            <template v-if="!mode"
              ><div class="row">
                <label class="check"><input type="checkbox" v-model="form.watermark" />预览水印</label
                ><label class="check"
                  ><input type="checkbox" v-model="form.downloadable" />允许下载与分享原件</label
                >
              </div>
              <small>预览支持 PDF、图片、DOCX、XLSX、PPTX 和文本。其他格式请允许下载。</small></template
            >
            <label class="check" v-if="batch && plan.unsupported && !form.downloadable">
              <input type="checkbox" v-model="skipUnsupported" />跳过 {{ plan.unsupported }} 份无法预览的文件
            </label>
            <small v-if="pickedFiles.length && plan.problem" class="red">{{ plan.problem }}</small>
          </fieldset>
          <button
            class="primary"
            v-if="!progress"
            :disabled="busy || (pickedFiles.length && !!plan.problem) || (batch && !pickedFiles.length)"
          >
            {{
              form.id
                ? '保存更改'
                : mode
                  ? '创建并打开'
                  : completed
                    ? '继续上传剩余 ' + (plan.jobs.length - completed) + ' 份'
                    : batch && pickedFiles.length
                      ? '确认归档 ' + plan.jobs.length + ' 份'
                      : '确认归档'
            }}
          </button>
          <div v-else class="transfer">
            <small aria-live="polite">{{ progress }}</small>
            <div class="row">
              <progress class="grow" max="100" :value="percent" />
              <button
                type="button"
                :disabled="signal.cancel"
                @click="
                  signal.cancel = true;
                  signal.stop?.();
                "
              >
                {{ signal.cancel ? '正在取消' : '取消上传' }}
              </button>
            </div>
          </div>
        </form>
        <div class="stack" v-else-if="popup === '安全设置'">
          <h3>{{ me.name }} · {{ me.department }}</h3>
          <small>{{
            me.temporary ? '首次登录或密码被重置，请先修改临时密码。' : '修改安全设置将撤销其他设备的会话。'
          }}</small>
          <label
            >当前密码<input type="password" v-model="form.current" autocomplete="current-password"
          /></label>
          <template v-if="!form.qr"
            ><label>新密码<input type="password" v-model="form.password" placeholder="请输入新密码" /></label
            ><button @click="security('password')" :disabled="busy">更改密码</button></template
          >
          <template v-if="!me.temporary">
            <b>双因素认证 · {{ me.otp ? '已开启' : '未开启' }}</b>
            <template v-if="form.qr"
              ><img width="180" :src="'data:image/png;base64,' + form.qr" alt="绑定二维码" /><small
                >使用身份验证器扫码或输入 {{ form.secret }}</small
              ></template
            >
            <label v-if="form.qr || me.otp"
              >动态验证码<input v-model="form.otp" inputmode="numeric" maxlength="6"
            /></label>
            <button :disabled="busy" @click="security(me.otp ? 'disable' : form.qr ? 'enable' : 'start')">
              {{ me.otp ? '关闭双因素认证' : form.qr ? '确认绑定' : '绑定身份验证器' }}
            </button>
          </template>
          <button @click="quit"><LogOut />退出登录</button>
        </div>
        <div class="stack" v-else-if="popup === '移入回收站' || popup === '删除协作稿'">
          <p>
            确认{{ popup }}「{{ form.title }}」？{{
              popup === '删除协作稿' ? '此操作将同时删除历史版本，无法撤销。' : '可在回收站中恢复。'
            }}
          </p>
          <button
            class="danger"
            :disabled="busy"
            @click="popup === '移入回收站' ? change(form, 'delete') : removeWork()"
          >
            确认{{ popup }}
          </button>
        </div>
        <form v-else @submit.prevent="saveUser" class="stack">
          <label v-if="['department', 'create', 'edit'].includes(form.action)"
            >{{ form.action === 'department' ? '部门名称' : '姓名'
            }}<input
              required
              maxlength="40"
              v-model.trim="form.name"
              pattern="[\p{Unified_Ideograph}〇]+"
              title="请只填写中文汉字"
              placeholder="请填写中文汉字"
          /></label>
          <label v-if="form.action === 'create'"
            >登录账号<input required v-model="form.login" autocomplete="off" placeholder="请输入账号"
          /></label>
          <template v-if="['approve', 'reject'].includes(form.action)">
            <p>{{ form.name }}（{{ form.login }}）申请加入「{{ form.department }}」。</p>
            <template v-if="form.action === 'approve'">
              <label
                >批准加入的部门<input
                  required
                  v-model.trim="form.department"
                  list="known-departments"
                  maxlength="40"
                  pattern="[\p{Unified_Ideograph}〇]+"
                  title="请只填写中文汉字"
              /></label>
              <datalist id="known-departments">
                <option v-for="d in dir.depts" :key="d.id" :value="d.name" />
              </datalist>
              <small
                >请核实身份及部门。批准后将创建普通员工账号，员工可查看全员及所属部门的共享资料。新部门将自动创建。</small
              >
            </template>
            <small v-else>拒绝后会移除本次申请，申请人可重新注册。</small>
          </template>
          <template v-if="['create', 'edit'].includes(form.action)">
            <label
              >所属部门<select required v-model="form.dept">
                <option v-for="d in dir.depts" :value="d.id">{{ d.name }}</option>
              </select></label
            >
            <label class="check"
              ><input type="checkbox" v-model="form.admin" />授予管理员权限（可访问全部档案）</label
            >
          </template>
          <label v-if="['create', 'reset'].includes(form.action)"
            >临时密码<input
              type="password"
              required
              v-model="form.password"
              autocomplete="new-password"
              placeholder="首次登录须更改"
          /></label>
          <p v-if="form.id && !['approve', 'reject'].includes(form.action)">
            {{ form.name }}（{{ form.login }}）的现有会话将失效。{{
              form.action === 'delete' ? '账号将被永久删除，已归档文件和审计记录将保留。' : ''
            }}
          </p>
          <button :class="['delete', 'reject'].includes(form.action) ? 'danger' : 'primary'" :disabled="busy">
            确认{{ popup }}
          </button>
        </form>
        <p class="error" v-if="error">{{ error }}</p>
      </div>
    </section>
  </div>
  <div v-if="toast" class="toast">{{ toast }}</div>
</template>
