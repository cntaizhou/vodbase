<template>
  <main class="page">
    <AgentChat @updated="onChatProject" />
    <section class="card">
      <div class="banner">{{ envText }}</div>
      <h1>{{ t("workbench.title") }}</h1>
      <p class="muted">{{ t("workbench.lead") }}</p>
      <div class="row" style="margin-bottom: 14px">
        <button @click="goMode('oneclick')">一键生成</button>
        <button class="secondary" @click="goMode('custom')">自定义组合</button>
        <span class="muted">默认一键生成。需要自己挑技能和模板时再用自定义组合；确认点和质检两种都不能关。</span>
      </div>
      <div class="grid six">
        <button v-for="item in types" :key="item.id" class="card" @click="go(item)">
          {{ kindName(item.id, item.name) }}
          <div class="muted">{{ item.children.map(childName).join("、") }}</div>
        </button>
      </div>
      <div class="row" style="margin-top: 14px">
        <button class="secondary" @click="goKind('promo')">{{ t("workbench.writer") }}</button>
        <button class="secondary" @click="goKind('promo')">{{ t("workbench.promo") }}</button>
        <button class="secondary" @click="goKind('graphic')">{{ t("workbench.graphic") }}</button>
        <button class="secondary" @click="goKind('social')">{{ t("workbench.social") }}</button>
        <button class="secondary" @click="router.push('/templates')">{{ t("workbench.templates") }}</button>
        <button class="secondary" @click="router.push('/assets-library')">资产库</button>
        <button class="secondary" @click="router.push('/usage')">用量与费用</button>
        <button class="secondary" @click="router.push('/cut')">{{ t("workbench.cut") }}</button>
        <button class="secondary" @click="router.push('/multilang')">{{ t("workbench.multilang") }}</button>
      </div>
    </section>

    <div class="grid two">
      <section class="card">
        <h2>待我确认</h2>
        <p class="muted">停在剧本、预览、成片或客户确认处的作品。点继续回到停住的那一步。</p>
        <p v-if="!waitingProjects.length" class="muted">现在没有等你确认的作品。</p>
        <div v-for="item in waitingProjects" :key="'wait-' + item.id" class="row" style="justify-content: space-between; margin: 8px 0">
          <div>
            <strong>{{ item.name }}</strong>
            <div class="muted">{{ kindName(item.kind || "", item.kind) }} · 在等：{{ item.waiting_for }}</div>
          </div>
          <router-link class="btn" :to="continuePath(item)">继续</router-link>
        </div>
      </section>
      <section class="card">
        <h2>进行中的作品</h2>
        <p class="muted">还在制作、尚未归档的作品。</p>
        <p v-if="!ongoingProjects.length" class="muted">没有进行中的作品。</p>
        <div v-for="item in ongoingProjects.slice(0, 8)" :key="'do-' + item.id" class="row" style="justify-content: space-between; margin: 8px 0">
          <div>
            <strong>{{ item.name }}</strong>
            <div class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ item.delivery_status || "制作中" }}</div>
          </div>
          <router-link class="btn secondary" :to="continuePath(item)">继续</router-link>
        </div>
      </section>
    </div>

    <section class="card">
      <h2>按客户分组</h2>
      <p class="muted">广告公司补充：作品按客户或项目分组，客户素材不串用。点客户名可筛选「我的作品」。</p>
      <p v-if="!clientGroups.length" class="muted">还没有按客户分组的作品。</p>
      <div class="row">
        <button
          v-for="group in clientGroups"
          :key="'cli-' + group.client"
          type="button"
          :class="clientFilter === group.client ? '' : 'secondary'"
          @click="clientFilter = group.client"
        >
          {{ group.client }}（{{ group.count }}）
        </button>
        <button v-if="clientFilter" class="secondary" type="button" @click="clientFilter = ''">全部客户</button>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("workbench.mine") }}</h2>
      <div class="row" style="margin-bottom: 10px">
        <input v-model="search" placeholder="搜索作品名称、客户或副标题" style="max-width: 240px" />
        <select v-model="kindFilter" style="max-width: 150px">
          <option value="">{{ t("workbench.filterAll") }}</option>
          <option v-for="item in types" :key="item.id" :value="item.id">{{ kindName(item.id, item.name) }}</option>
        </select>
        <select v-model="statusFilter" style="max-width: 160px">
          <option value="">全部进度</option>
          <option v-for="item in statusOptions" :key="item" :value="item">{{ item }}</option>
        </select>
        <select v-model="deliveryFilter" style="max-width: 160px">
          <option value="">全部接活状态</option>
          <option value="制作中">制作中</option>
          <option value="待客户确认">待客户确认</option>
          <option value="已交付">已交付</option>
        </select>
      </div>
      <p v-if="!visibleProjects.length" class="muted">{{ t("workbench.empty") }}</p>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th @click="toggleSort('name')" style="cursor: pointer">作品</th>
              <th>类型</th>
              <th>进度</th>
              <th>接活状态</th>
              <th>客户或委托方</th>
              <th>截止日期</th>
              <th>最近修改</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in table.getRowModel().rows" :key="row.original.id">
              <td>
                <strong>{{ row.original.name }}</strong>
                <div v-if="row.original.waiting_for" class="muted">在等：{{ row.original.waiting_for }}</div>
              </td>
              <td>{{ kindName(row.original.kind || "", row.original.kind) }}<span v-if="row.original.subtype"> · {{ row.original.subtype }}</span></td>
              <td>{{ row.original.status }}</td>
              <td>{{ row.original.delivery_status || "制作中" }}</td>
              <td>{{ row.original.client || "未填" }}</td>
              <td>{{ row.original.deadline || "未填" }}</td>
              <td>{{ row.original.updated_at }}</td>
              <td>
                <div class="row">
                  <router-link class="btn" :to="continuePath(row.original)">{{ t("workbench.continue") }}</router-link>
                  <button class="secondary" type="button" @click="archiveProject(row.original.id, true)">归档</button>
                  <button class="secondary" type="button" @click="moveToTrash(row.original.id)">移到回收站</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="card">
      <h2>我的流程</h2>
      <p v-if="!flows.length" class="muted">还没有保存流程。进入作品的「能力库与我的流程」，勾选能力后可以保存为我的流程。</p>
      <div v-for="item in flows" :key="item.id" class="row" style="justify-content: space-between; margin: 8px 0">
        <div>
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ item.enabled.length }} 项能力 · 自定义组合</div>
        </div>
        <button class="secondary" type="button" @click="startFlow(item)">用这个流程开始</button>
      </div>
    </section>

    <section class="card">
      <h2>已归档</h2>
      <p class="muted">归档不是删除，也不是回收站。归档的作品可以继续查看或取消归档。</p>
      <p v-if="!archivedProjects.length" class="muted">没有已归档的作品。</p>
      <div v-for="item in archivedProjects" :key="'arch-' + item.id" class="row" style="justify-content: space-between; margin: 8px 0">
        <div>
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ item.delivery_status || "制作中" }} · {{ item.updated_at }}</div>
        </div>
        <div class="row">
          <router-link class="btn secondary" :to="continuePath(item)">查看</router-link>
          <button class="secondary" type="button" @click="archiveProject(item.id, false)">取消归档</button>
        </div>
      </div>
    </section>

    <section class="card">
      <h2>回收站</h2>
      <p class="muted">移到回收站的作品和文件会保留，可以恢复。彻底删除后作品目录和导出文件不能恢复。</p>
      <p v-if="!trash.length" class="muted">回收站是空的。</p>
      <div v-for="item in trash" :key="'trash-' + item.id" class="row" style="justify-content: space-between; margin: 8px 0">
        <div>
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · 移入时间 {{ item.deleted_at }}</div>
        </div>
        <div class="row">
          <button class="secondary" type="button" @click="restoreTrash(item.id)">恢复</button>
          <button class="secondary" type="button" @click="purgeTrash(item.id)">彻底删除</button>
        </div>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { createColumnHelper, getCoreRowModel, getSortedRowModel, useVueTable, type SortingState } from "@tanstack/vue-table";
import { api } from "../api/client";
import AgentChat from "../components/AgentChat.vue";
import { childName, kindName, t } from "../i18n";

type TypeItem = { id: string; name: string; children: string[]; phase1: boolean };
type ProjectItem = {
  id: string;
  name: string;
  kind?: string;
  subtype?: string;
  status: string;
  step?: string;
  updated_at: string;
  archived?: boolean;
  delivery_status?: string;
  client?: string;
  deadline?: string;
  waiting_for?: string;
  continue_station?: string;
};
type FlowItem = { id: string; name: string; enabled: string[] };
type TrashItem = { id: string; name: string; kind?: string; status: string; deleted_at: string };

const router = useRouter();
const types = ref<TypeItem[]>([]);
const projects = ref<ProjectItem[]>([]);
const flows = ref<FlowItem[]>([]);
const trash = ref<TrashItem[]>([]);
const clientGroups = ref<{ client: string; count: number }[]>([]);
const envText = ref(t("workbench.envChecking"));
const search = ref("");
const kindFilter = ref("");
const statusFilter = ref("");
const deliveryFilter = ref("");
const clientFilter = ref("");

const statusOptions = computed(() => Array.from(new Set(projects.value.map((item) => item.status).filter(Boolean))));
const activeProjects = computed(() => projects.value.filter((item) => !item.archived));
const waitingProjects = computed(() => activeProjects.value.filter((item) => item.waiting_for));
const ongoingProjects = computed(() => activeProjects.value.filter((item) => !item.waiting_for && item.delivery_status !== "已交付"));
const archivedProjects = computed(() => projects.value.filter((item) => item.archived));
const visibleProjects = computed(() => {
  const needle = search.value.trim().toLowerCase();
  return activeProjects.value.filter((item) => {
    if (kindFilter.value && item.kind !== kindFilter.value) return false;
    if (statusFilter.value && item.status !== statusFilter.value) return false;
    if (deliveryFilter.value && (item.delivery_status || "制作中") !== deliveryFilter.value) return false;
    if (clientFilter.value && (item.client || "未指定客户") !== clientFilter.value) return false;
    if (needle && !`${item.name} ${item.client || ""} ${item.subtype || ""}`.toLowerCase().includes(needle)) return false;
    return true;
  });
});

const sorting = ref<SortingState>([]);
const columnHelper = createColumnHelper<ProjectItem>();
const columns = [
  columnHelper.accessor("name", { header: "作品" }),
  columnHelper.accessor("kind", { header: "类型" }),
  columnHelper.accessor("status", { header: "进度" }),
  columnHelper.accessor("delivery_status", { header: "接活状态" }),
  columnHelper.accessor("client", { header: "客户或委托方" }),
  columnHelper.accessor("deadline", { header: "截止日期" }),
  columnHelper.accessor("updated_at", { header: "最近修改" }),
];
const table = useVueTable({
  get data() {
    return visibleProjects.value;
  },
  columns,
  state: {
    get sorting() {
      return sorting.value;
    },
  },
  onSortingChange: (updater) => {
    sorting.value = typeof updater === "function" ? updater(sorting.value) : updater;
  },
  getCoreRowModel: getCoreRowModel(),
  getSortedRowModel: getSortedRowModel(),
});

function toggleSort(key: string) {
  const current = sorting.value[0];
  if (current && current.id === key) {
    sorting.value = current.desc ? [] : [{ id: key, desc: true }];
  } else {
    sorting.value = [{ id: key, desc: false }];
  }
}

function continuePath(item: ProjectItem) {
  const station = item.waiting_for && item.continue_station ? item.continue_station : "home";
  return `/project/${item.id}/studio/${station}`;
}

function go(item: TypeItem) {
  if (item.id === "audio") {
    router.push("/cut?kind=audio");
    return;
  }
  router.push({ path: "/create", query: { kind: item.id } });
}

function goKind(kind: string) {
  router.push({ path: "/create", query: { kind } });
}

function goMode(mode: string) {
  router.push({ path: "/create", query: { kind: "promo", mode } });
}

function startFlow(item: FlowItem) {
  router.push({ path: "/create", query: { kind: "promo", mode: "custom", flow: item.id } });
}

function onChatProject(id: string) {
  if (id) router.push("/project/" + id);
}

async function loadProjects() {
  projects.value = await api<ProjectItem[]>("/api/projects");
}

async function loadClients() {
  try {
    const data = await api<{ groups: { client: string; count: number }[] }>("/api/clients");
    clientGroups.value = data.groups || [];
  } catch {
    clientGroups.value = [];
  }
}

async function loadTrash() {
  const data = await api<{ items: TrashItem[] }>("/api/trash");
  trash.value = data.items || [];
}

async function moveToTrash(id: string) {
  if (!window.confirm("把这部作品移到回收站？作品和文件会保留，可以从回收站恢复。")) return;
  try {
    await api(`/api/projects/${id}/trash`, { method: "POST" });
    await Promise.all([loadProjects(), loadTrash(), loadClients()]);
  } catch (err) {
    window.alert(err instanceof Error ? err.message : "没有移到回收站");
  }
}

async function archiveProject(id: string, archived: boolean) {
  try {
    await api(`/api/projects/${id}/archive`, { method: "POST", body: JSON.stringify({ archived }) });
    await Promise.all([loadProjects(), loadClients()]);
  } catch (err) {
    window.alert(err instanceof Error ? err.message : "归档状态没有保存");
  }
}

async function restoreTrash(id: string) {
  try {
    await api(`/api/trash/${id}/restore`, { method: "POST" });
    await Promise.all([loadProjects(), loadTrash(), loadClients()]);
  } catch (err) {
    window.alert(err instanceof Error ? err.message : "没有恢复");
  }
}

async function purgeTrash(id: string) {
  if (!window.confirm("彻底删除后作品目录和导出文件不能恢复，确定吗？")) return;
  try {
    await api(`/api/trash/${id}`, { method: "DELETE" });
    await loadTrash();
  } catch (err) {
    window.alert(err instanceof Error ? err.message : "没有彻底删除");
  }
}

onMounted(async () => {
  const typeData = await api<{ types: TypeItem[] }>("/api/types");
  types.value = typeData.types;
  await Promise.all([loadProjects(), loadTrash(), loadClients()]);
  const flowData = await api<{ items: FlowItem[] }>("/api/workspace/flows");
  flows.value = flowData.items || [];
  const env = await api<{ ready: boolean; node: string; python: string; ffmpeg: string; gpu: string }>("/api/env");
  envText.value = env.ready
    ? t("workbench.envReady", { gpu: env.gpu })
    : t("workbench.envWait", { node: env.node, python: env.python, ffmpeg: env.ffmpeg });
});
</script>
