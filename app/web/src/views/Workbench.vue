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
        <button class="secondary" @click="router.push('/cut')">{{ t("workbench.cut") }}</button>
        <button class="secondary" @click="router.push('/multilang')">{{ t("workbench.multilang") }}</button>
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
      <h2>{{ t("workbench.mine") }}</h2>
      <label>{{ t("workbench.filter") }}</label>
      <select v-model="kindFilter">
        <option value="">{{ t("workbench.filterAll") }}</option>
        <option v-for="item in types" :key="item.id" :value="item.id">{{ kindName(item.id, item.name) }}</option>
      </select>
      <p v-if="!visibleProjects.length" class="muted">{{ t("workbench.empty") }}</p>
      <div v-for="item in visibleProjects" :key="item.id" class="row" style="justify-content: space-between; margin: 8px 0">
        <div>
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ item.delivery_status || "制作中" }} · {{ item.updated_at }}</div>
        </div>
        <div class="row">
          <router-link class="btn" :to="'/project/' + item.id + '/studio/home'">{{ t("workbench.continue") }}</router-link>
          <router-link class="btn secondary" :to="'/project/' + item.id">旧版长页</router-link>
          <button class="secondary" type="button" @click="archiveProject(item.id, true)">归档</button>
          <button class="secondary" type="button" @click="moveToTrash(item.id)">移到回收站</button>
        </div>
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
          <router-link class="btn secondary" :to="'/project/' + item.id + '/studio/home'">查看</router-link>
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
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api } from "../api/client";
import AgentChat from "../components/AgentChat.vue";
import { childName, kindName, t } from "../i18n";

type TypeItem = { id: string; name: string; children: string[]; phase1: boolean };
type ProjectItem = { id: string; name: string; kind?: string; status: string; updated_at: string; archived?: boolean; delivery_status?: string };
type FlowItem = { id: string; name: string; enabled: string[] };
type TrashItem = { id: string; name: string; kind?: string; status: string; deleted_at: string };

const router = useRouter();
const types = ref<TypeItem[]>([]);
const projects = ref<ProjectItem[]>([]);
const flows = ref<FlowItem[]>([]);
const trash = ref<TrashItem[]>([]);
const envText = ref(t("workbench.envChecking"));
const kindFilter = ref("");
const visibleProjects = computed(() =>
  (kindFilter.value ? projects.value.filter((item) => item.kind === kindFilter.value) : projects.value).filter(
    (item) => !item.archived,
  ),
);
const archivedProjects = computed(() => projects.value.filter((item) => item.archived));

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

async function loadTrash() {
  const data = await api<{ items: TrashItem[] }>("/api/trash");
  trash.value = data.items || [];
}

async function moveToTrash(id: string) {
  if (!window.confirm("把这部作品移到回收站？作品和文件会保留，可以从回收站恢复。")) return;
  try {
    await api(`/api/projects/${id}/trash`, { method: "POST" });
    await Promise.all([loadProjects(), loadTrash()]);
  } catch (err) {
    window.alert(err instanceof Error ? err.message : "没有移到回收站");
  }
}

async function archiveProject(id: string, archived: boolean) {
  try {
    await api(`/api/projects/${id}/archive`, { method: "POST", body: JSON.stringify({ archived }) });
    await loadProjects();
  } catch (err) {
    window.alert(err instanceof Error ? err.message : "归档状态没有保存");
  }
}

async function restoreTrash(id: string) {
  try {
    await api(`/api/trash/${id}/restore`, { method: "POST" });
    await Promise.all([loadProjects(), loadTrash()]);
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
  await Promise.all([loadProjects(), loadTrash()]);
  const flowData = await api<{ items: FlowItem[] }>("/api/workspace/flows");
  flows.value = flowData.items || [];
  const env = await api<{ ready: boolean; node: string; python: string; ffmpeg: string; gpu: string }>("/api/env");
  envText.value = env.ready
    ? t("workbench.envReady", { gpu: env.gpu })
    : t("workbench.envWait", { node: env.node, python: env.python, ffmpeg: env.ffmpeg });
});
</script>
