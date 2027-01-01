<script setup>
import { ref, onMounted } from 'vue';
import { Plus, Check, Trash2, ArrowUp, ArrowDown, Pencil, X } from 'lucide-vue-next';
import { api } from './api';
import Folder from './Folder.vue';
const emit = defineEmits(['changed', 'pending']);
const items = ref([]),
  busy = ref(false),
  error = ref(''),
  name = ref(''),
  editing = ref(null),
  draft = ref(''),
  removing = ref(null),
  target = ref('');
function reset() {
  editing.value = removing.value = null;
  draft.value = target.value = error.value = '';
}
async function save(action, item) {
  if (busy.value) return;
  busy.value = true;
  emit('pending', true);
  error.value = '';
  try {
    const body = { action, id: item?.id };
    if (action === 'create') body.name = name.value;
    if (action === 'rename') body.name = draft.value;
    if (action === 'delete' && target.value !== '') body.target = target.value;
    const result = action ? await api('categories/manage', body) : await api('categories');
    items.value = result.items;
    if (action === 'create') name.value = '';
    reset();
    if (action) emit('changed', result.items, body);
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
    emit('pending', false);
  }
}
function edit(item) {
  reset();
  editing.value = item;
  draft.value = item.name;
}
function remove(item) {
  reset();
  removing.value = item;
}
onMounted(() => save());
</script>
<template>
  <div class="stack categories">
    <template v-if="!removing">
      <p>档案和协作稿共用分类。更改名称或顺序会同时更新两个列表。</p>
      <form @submit.prevent="save('create')" class="row">
        <input
          required
          v-model.trim="name"
          maxlength="40"
          aria-label="新分类名称"
          placeholder="输入新分类名称"
        />
        <button class="primary" :disabled="busy || !name || !!editing"><Plus />新增分类</button>
      </form>
      <div class="category-list">
        <div v-for="(c, i) in items" :key="c.id" class="row">
          <Folder :i="(c.id - 1) % 5" />
          <form v-if="editing?.id === c.id" @submit.prevent="save('rename', c)" class="row grow">
            <input v-model.trim="draft" required maxlength="40" aria-label="修改分类名称" />
            <button class="icon" title="保存名称" :disabled="busy || !draft"><Check /></button>
            <button type="button" class="icon" title="取消" @click="reset" :disabled="busy"><X /></button>
          </form>
          <template v-else>
            <div class="grow">
              <b>{{ c.name }}</b
              ><small>档案 {{ c.archives }} · 协作稿 {{ c.works }}</small>
            </div>
            <div class="actions">
              <button
                title="上移"
                class="icon"
                :disabled="busy || i === 0 || !!editing"
                @click="save('up', c)"
              >
                <ArrowUp />
              </button>
              <button
                title="下移"
                class="icon"
                :disabled="busy || i === items.length - 1 || !!editing"
                @click="save('down', c)"
              >
                <ArrowDown />
              </button>
              <button title="重命名" class="icon" :disabled="busy || !!editing" @click="edit(c)">
                <Pencil />
              </button>
              <button title="删除分类" class="icon" :disabled="busy || !!editing" @click="remove(c)">
                <Trash2 />
              </button>
            </div>
          </template>
        </div>
      </div>
      <small>档案数量包含回收站中的文件。“未分类”为系统保留项。</small>
    </template>
    <form v-else @submit.prevent="save('delete', removing)">
      <h3>删除「{{ removing.name }}」？</h3>
      <template v-if="removing.archives + removing.works">
        <p>
          该分类包含 {{ removing.archives }} 份档案和
          {{ removing.works }} 份协作稿。请选择转入位置，原有内容和访问权限会保留。
        </p>
        <label
          >转入分类<select required v-model="target">
            <option disabled value="">请选择转入位置</option>
            <option v-for="c in items.filter((c) => c.id !== removing.id)" :key="c.id" :value="c.id">
              {{ c.name }}
            </option>
            <option :value="0">未分类</option>
          </select></label
        >
      </template>
      <p v-else>该分类为空，删除后可重新创建。</p>
      <div class="row">
        <div class="grow"></div>
        <button type="button" @click="reset" :disabled="busy">取消</button>
        <button class="danger" :disabled="busy">
          {{ removing.archives + removing.works ? '转移并删除分类' : '确认删除分类' }}
        </button>
      </div>
    </form>
    <p class="error" v-if="error">{{ error }}</p>
  </div>
</template>
