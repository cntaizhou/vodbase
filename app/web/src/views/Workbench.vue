<template>
  <main class="page">
    <FirstRunGuide v-if="showGuide" @done="onGuideDone" />

    <section class="card" v-if="isReviewer">
      <div class="section-head"><h2>{{ t("wb.reviewing") }}</h2></div>
      <p class="banner">{{ t("wb.reviewerBanner") }}</p>
      <p class="muted">{{ t("wb.reviewingHint") }}</p>
      <p v-if="!reviewTasks.length" class="empty-note">{{ t("wb.reviewingEmpty") }}</p>
      <div v-for="item in reviewTasks" :key="'rev-' + item.id" class="list-row">
        <div class="list-row-main">
          <strong>{{ item.name }}</strong>
          <span class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ item.updated_at }}</span>
        </div>
        <router-link class="btn small" :to="continuePath(item)">{{ t("wb.reviewingOpen") }}</router-link>
      </div>
    </section>
    <div class="wb-hero" v-if="!isReviewer">
      <section class="card wb-hero-main">
        <div class="eyebrow">{{ t("workbench.eyebrow") }}</div>
        <h1>{{ t("workbench.title") }}</h1>
        <p class="muted lead">{{ t("workbench.lead") }}</p>
        <div class="banner" style="margin-top: 12px">{{ envText }}</div>
        <div v-if="noModels" class="banner row" style="justify-content: space-between; flex-wrap: wrap">
          <span>{{ t("guide.noModelBanner") }}</span>
          <t-button theme="default" variant="outline" size="small" type="button" @click="showGuide = true">{{ t("guide.openGuide") }}</t-button>
        </div>
        <div class="mode-buttons">
          <button class="cta" @click="goMode('oneclick')">{{ t("overview.oneClick") }} <span aria-hidden="true">→</span></button>
          <t-button theme="default" variant="outline" @click="goMode('custom')">{{ t("overview.customCombo") }}</t-button>
          <span class="muted" style="font-size: 12.5px">{{ t("wb.modeHint") }}</span>
        </div>
        <div class="eyebrow" style="margin-top: 18px; color: var(--muted)">{{ t("workbench.quickTitle") }}</div>
        <div class="quick-links">
          <button class="quick-link" type="button" :title="quickHint('writer')" @click="goQuick('writer')">{{ t("workbench.writer") }}</button>
          <button class="quick-link" type="button" :title="quickHint('promo')" @click="goQuick('promo')">{{ t("workbench.promo") }}</button>
          <button class="quick-link" type="button" :title="quickHint('graphic')" @click="goQuick('graphic')">{{ t("workbench.graphic") }}</button>
          <button class="quick-link" type="button" :title="quickHint('social')" @click="goQuick('social')">{{ t("workbench.social") }}</button>
          <button class="quick-link" type="button" :title="quickHint('cut')" @click="goQuick('cut')">{{ t("workbench.cut") }}</button>
          <button class="quick-link" type="button" :title="quickHint('multilang')" @click="goQuick('multilang')">{{ t("workbench.multilang") }}</button>
          <button class="quick-link" type="button" @click="router.push('/templates')">{{ t("workbench.templates") }}</button>
          <button class="quick-link" type="button" @click="router.push('/assets-library')">{{ t("nav.assets") }}</button>
        </div>
        <p class="muted" style="font-size: 12px; margin-top: 6px">{{ t("wb.quickTrail") }}：{{ quickHint('writer') }}；{{ quickHint('promo') }}；{{ quickHint('cut') }}；{{ quickHint('multilang') }}</p>
      </section>

      <div class="wb-side">
        <AgentChat @updated="onChatProject" />
      </div>
    </div>

    <section class="card wb-types">
      <div class="section-head">
        <h2>{{ t("workbench.typesTitle") }}</h2>
        <span class="muted" style="font-size: 12.5px">{{ t("workbench.typesHint") }}</span>
      </div>
      <div class="type-grid">
        <button v-for="item in types" :key="item.id" class="type-card" @click="go(item)">
          <span class="type-top">
            <span class="type-seal">{{ typeSeal(item.id) }}</span>
            <span class="type-arrow" aria-hidden="true">→</span>
          </span>
          <span class="type-name">{{ kindName(item.id, item.name) }}</span>
          <span class="type-children">{{ item.children.map(childName).join(" · ") }}</span>
        </button>
      </div>
    </section>

    <div class="wb-columns">
      <section class="card">
        <div class="section-head"><h2>{{ t("wb.waiting") }}</h2></div>
        <p class="muted">{{ t("wb.waitingHint") }}</p>
        <p v-if="!waitingProjects.length" class="empty-note">{{ t("wb.waitingEmpty") }}</p>
        <div v-for="item in waitingProjects" :key="'wait-' + item.id" class="list-row">
          <div class="list-row-main">
            <strong>{{ item.name }}</strong>
            <span class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ t("wb.waitingFor", { name: item.waiting_for || "" }) }}</span>
          </div>
          <router-link class="btn small" :to="continuePath(item)">{{ t("workbench.continue") }}</router-link>
        </div>
      </section>
      <section class="card">
        <div class="section-head"><h2>{{ t("wb.ongoing") }}</h2></div>
        <p class="muted">{{ t("wb.ongoingHint") }}</p>
        <p v-if="!ongoingProjects.length" class="empty-note">{{ t("wb.ongoingEmpty") }}</p>
        <div v-for="item in ongoingProjects.slice(0, 8)" :key="'do-' + item.id" class="list-row">
          <div class="list-row-main">
            <strong>{{ item.name }}</strong>
            <span class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ deliveryLabel(item.delivery_status) }}</span>
          </div>
          <router-link class="btn secondary small" :to="continuePath(item)">{{ t("workbench.continue") }}</router-link>
        </div>
      </section>
    </div>

    <section class="card">
      <div class="section-head"><h2>{{ t("wb.clients") }}</h2></div>
      <p class="muted">{{ t("wb.clientsHint") }}</p>
      <p v-if="!clientGroups.length" class="empty-note">{{ t("wb.clientsEmpty") }}</p>
      <div class="client-chips">
        <button
          v-for="group in clientGroups"
          :key="'cli-' + group.client"
          type="button"
          :class="clientFilter === group.client ? '' : 'secondary'"
          @click="clientFilter = group.client"
        >
          {{ group.client }}（{{ group.count }}）
        </button>
        <t-button theme="default" variant="outline" v-if="clientFilter" type="button" @click="clientFilter = ''">{{ t("wb.allClients") }}</t-button>
      </div>
    </section>

    <section class="card">
      <div class="section-head"><h2>{{ t("workbench.mine") }}</h2></div>
      <div class="toolbar">
        <t-input v-model="search" :placeholder="t('wb.searchPh')" style="max-width: 250px" />
        <t-select :placeholder="t('workbench.filterAll')"  v-model="kindFilter" style="max-width: 150px">
          <t-option value="">{{ t("workbench.filterAll") }}</t-option>
          <t-option v-for="item in types" :key="item.id" :value="item.id">{{ kindName(item.id, item.name) }}</t-option>
        </t-select>
        <t-select :placeholder="t('wb.allStatus')"  v-model="statusFilter" style="max-width: 160px">
          <t-option value="">{{ t("wb.allStatus") }}</t-option>
          <t-option v-for="item in statusOptions" :key="item" :value="item">{{ item }}</t-option>
        </t-select>
        <t-select :placeholder="t('wb.allDelivery')"  v-model="deliveryFilter" style="max-width: 160px">
          <t-option value="">{{ t("wb.allDelivery") }}</t-option>
          <t-option value="制作中">{{ t("wb.delivery.making") }}</t-option>
          <t-option value="待客户确认">{{ t("wb.delivery.review") }}</t-option>
          <t-option value="已交付">{{ t("wb.delivery.delivered") }}</t-option>
        </t-select>
      </div>
      <p v-if="!visibleProjects.length" class="empty-note">{{ t("workbench.empty") }}</p>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th @click="toggleSort('name')" style="cursor: pointer">{{ t("wb.col.name") }} <span class="muted">↕</span></th>
              <th>{{ t("wb.col.kind") }}</th>
              <th>{{ t("wb.col.status") }}</th>
              <th>{{ t("wb.col.delivery") }}</th>
              <th>{{ t("wb.col.client") }}</th>
              <th>{{ t("wb.col.deadline") }}</th>
              <th>{{ t("wb.col.updated") }}</th>
              <th>{{ t("wb.col.actions") }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in table.getRowModel().rows" :key="row.original.id">
              <td>
                <strong>{{ row.original.name }}</strong>
                <div v-if="row.original.waiting_for" class="muted">{{ t("wb.waitingFor", { name: row.original.waiting_for }) }}</div>
              </td>
              <td>{{ kindName(row.original.kind || "", row.original.kind) }}<span v-if="row.original.subtype"> · {{ row.original.subtype }}</span></td>
              <td><span class="status-pill">{{ row.original.status }}</span></td>
              <td>{{ deliveryLabel(row.original.delivery_status) }}</td>
              <td>{{ row.original.client || t("wb.unfilled") }}</td>
              <td>{{ row.original.deadline || t("wb.unfilled") }}</td>
              <td class="muted">{{ row.original.updated_at }}</td>
              <td>
                <div class="row" style="gap: 6px; flex-wrap: nowrap">
                  <router-link class="btn small" :to="continuePath(row.original)">{{ t("workbench.continue") }}</router-link>
                  <t-button theme="default" variant="outline" size="small" type="button" @click="archiveProject(row.original.id, true)">{{ t("wb.archive") }}</t-button>
                  <t-button theme="default" variant="outline" size="small" type="button" @click="moveToTrash(row.original.id)">{{ t("wb.toTrash") }}</t-button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="wb-columns">
      <section class="card">
        <div class="section-head"><h2>{{ t("wb.flows") }}</h2></div>
        <p v-if="!flows.length" class="empty-note">{{ t("wb.flowsEmpty") }}</p>
        <div v-for="item in flows" :key="item.id" class="list-row">
          <div class="list-row-main">
            <strong>{{ item.name }}</strong>
            <span class="muted">{{ t("wb.flowMeta", { n: item.enabled.length }) }}</span>
          </div>
          <t-button theme="default" variant="outline" size="small" type="button" @click="startFlow(item)">{{ t("wb.startFlow") }}</t-button>
        </div>
      </section>

      <section class="card">
        <div class="section-head"><h2>{{ t("wb.archived") }}</h2></div>
        <p class="muted">{{ t("wb.archivedHint") }}</p>
        <p v-if="!archivedProjects.length" class="empty-note">{{ t("wb.archivedEmpty") }}</p>
        <div v-for="item in archivedProjects" :key="'arch-' + item.id" class="list-row">
          <div class="list-row-main">
            <strong>{{ item.name }}</strong>
            <span class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ deliveryLabel(item.delivery_status) }} · {{ item.updated_at }}</span>
          </div>
          <div class="list-row-actions">
            <router-link class="btn secondary small" :to="continuePath(item)">{{ t("wb.view") }}</router-link>
            <t-button theme="default" variant="outline" size="small" type="button" @click="archiveProject(item.id, false)">{{ t("wb.unarchive") }}</t-button>
          </div>
        </div>
      </section>
    </div>

    <section class="card" id="trash">
      <div class="section-head"><h2>{{ t("wb.trash") }}</h2></div>
      <p class="muted">{{ t("wb.trashHint") }}</p>
      <p v-if="!trash.length" class="empty-note">{{ t("wb.trashEmpty") }}</p>
      <div v-for="item in trash" :key="'trash-' + item.id" class="list-row">
        <div class="list-row-main">
          <strong>{{ item.name }}</strong>
          <span class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ t("wb.deletedAt", { time: item.deleted_at }) }}</span>
        </div>
        <div class="list-row-actions">
          <t-button theme="default" variant="outline" size="small" type="button" @click="restoreTrash(item.id)">{{ t("wb.restore") }}</t-button>
          <t-button theme="default" variant="outline" size="small" type="button" @click="purgeTrash(item.id)">{{ t("wb.purge") }}</t-button>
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
import FirstRunGuide from "../components/FirstRunGuide.vue";
import { childName, kindName, t } from "../i18n";
import { confirmDialog, toastError } from "../ui";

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
  film_confirmed?: boolean;
};
type FlowItem = { id: string; name: string; enabled: string[] };
type TrashItem = { id: string; name: string; kind?: string; status: string; deleted_at: string };

const SEALS: Record<string, string> = {
  drama: "剧",
  promo: "广",
  anime: "漫",
  graphic: "图",
  three: "3D",
  audio: "声",
  social: "社",
};

const router = useRouter();
const types = ref<TypeItem[]>([]);
const projects = ref<ProjectItem[]>([]);
const flows = ref<FlowItem[]>([]);
const trash = ref<TrashItem[]>([]);
const clientGroups = ref<{ client: string; count: number }[]>([]);
const envText = ref(t("workbench.envChecking"));
const showGuide = ref(false);
const noModels = ref(false);
const search = ref("");
const kindFilter = ref("");
const statusFilter = ref("");
const deliveryFilter = ref("");
const clientFilter = ref("");
const isReviewer = ref(false);
const reviewTasks = ref<ProjectItem[]>([]);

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
  columnHelper.accessor("name", { header: () => t("wb.col.name") }),
  columnHelper.accessor("kind", { header: () => t("wb.col.kind") }),
  columnHelper.accessor("status", { header: () => t("wb.col.status") }),
  columnHelper.accessor("delivery_status", { header: () => t("wb.col.delivery") }),
  columnHelper.accessor("client", { header: () => t("wb.col.client") }),
  columnHelper.accessor("deadline", { header: () => t("wb.col.deadline") }),
  columnHelper.accessor("updated_at", { header: () => t("wb.col.updated") }),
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

function typeSeal(id: string) {
  return SEALS[id] || "千";
}

function toggleSort(key: string) {
  const current = sorting.value[0];
  if (current && current.id === key) {
    sorting.value = current.desc ? [] : [{ id: key, desc: true }];
  } else {
    sorting.value = [{ id: key, desc: false }];
  }
}

function deliveryLabel(value?: string) {
  const map: Record<string, string> = { "制作中": "wb.delivery.making", "待客户确认": "wb.delivery.review", "已交付": "wb.delivery.delivered" };
  const key = map[value || "制作中"] || "wb.delivery.making";
  const label = t(key);
  return label === key ? value || "" : label;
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

type QuickKey = "writer" | "promo" | "graphic" | "social" | "cut" | "multilang";

function quickTarget(kind: QuickKey): { path: string; label: string } {
  const waiting = waitingProjects.value;
  if (kind === "writer") {
    // 已有待确认稿 → 直接回编剧台的确认处；否则先写稿，写完后仍停在确认剧本
    const target = waiting.find(
      (item) => item.continue_station === "writer" || /剧本|脚本|文案/.test(String(item.waiting_for || "")),
    );
    if (target) return { path: `/project/${target.id}/studio/writer`, label: t("wb.quickContinue", { kind: t("workbench.writer"), name: target.name, step: target.waiting_for || t("workbench.writer") }) };
    return { path: "/create?kind=promo", label: t("wb.quickNewWriter") };
  }
  if (kind === "promo" || kind === "graphic" || kind === "social") {
    // 同类型已有停在确认处（剧本 / 预览 / 成片）的作品 → 直接继续；否则新建对应类型
    const target = waiting.find(
      (item) => item.kind === kind && (item.continue_station === "writer" || /确认/.test(String(item.waiting_for || ""))),
    );
    const labelKind = kind === "promo" ? t("workbench.promo") : kind === "graphic" ? t("workbench.graphic") : t("workbench.social");
    if (target) return { path: continuePath(target), label: t("wb.quickContinue", { kind: labelKind, name: target.name, step: target.waiting_for || "" }) };
    return { path: `/create?kind=${kind}`, label: t("wb.quickNewKind", { kind: labelKind }) };
  }
  if (kind === "cut") {
    // 已有停在预览 / 成片确认或需要重剪的作品 → 直接回时间线台；否则导入已有素材
    const target = waiting.find(
      (item) => ["timeline", "storyboard"].includes(String(item.continue_station || "")) && /确认预览|确认成片|重新粗剪|确认字幕/.test(String(item.waiting_for || "")),
    );
    if (target) return { path: continuePath(target), label: t("wb.quickCutContinue", { name: target.name, step: target.waiting_for || "" }) };
    return { path: "/cut", label: t("wb.quickCutNew") };
  }
  // 多语言版本：已有确认成片的作品 → 直接进导出台选语言；否则先进多语言入口选作品
  const target = activeProjects.value.find((item) => item.film_confirmed);
  if (target) return { path: `/project/${target.id}/studio/export?focus=lang`, label: t("wb.quickLangContinue", { name: target.name }) };
  return { path: "/multilang", label: t("wb.quickLangNew") };
}

function quickHint(kind: QuickKey): string {
  return quickTarget(kind).label;
}

function goQuick(kind: QuickKey) {
  router.push(quickTarget(kind).path);
}

function goMode(mode: string) {
  router.push({ path: "/create", query: { kind: "promo", mode } });
}

function startFlow(item: FlowItem) {
  router.push({ path: "/create", query: { kind: "promo", mode: "custom", flow: item.id } });
}

function onChatProject(id: string) {
  if (id) router.push(`/project/${id}/studio/home`);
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
  if (!(await confirmDialog({ body: t("wb.confirmTrash"), danger: true }))) return;
  try {
    await api(`/api/projects/${id}/trash`, { method: "POST" });
    await Promise.all([loadProjects(), loadTrash(), loadClients()]);
  } catch (err) {
    toastError(err instanceof Error ? err.message : t("wb.trashFailed"));
  }
}

async function archiveProject(id: string, archived: boolean) {
  try {
    await api(`/api/projects/${id}/archive`, { method: "POST", body: JSON.stringify({ archived }) });
    await Promise.all([loadProjects(), loadClients()]);
  } catch (err) {
    toastError(err instanceof Error ? err.message : t("wb.archiveFailed"));
  }
}

async function restoreTrash(id: string) {
  try {
    await api(`/api/trash/${id}/restore`, { method: "POST" });
    await Promise.all([loadProjects(), loadTrash(), loadClients()]);
  } catch (err) {
    toastError(err instanceof Error ? err.message : t("wb.restoreFailed"));
  }
}

async function purgeTrash(id: string) {
  if (!(await confirmDialog({ body: t("wb.confirmPurge"), danger: true }))) return;
  try {
    await api(`/api/trash/${id}`, { method: "DELETE" });
    await loadTrash();
  } catch (err) {
    toastError(err instanceof Error ? err.message : t("wb.purgeFailed"));
  }
}

onMounted(async () => {
  try {
    const me = await api<{ account?: { role?: string } }>("/api/auth/me");
    isReviewer.value = me.account?.role === "reviewer";
    if (isReviewer.value) {
      const tasks = await api<{ items: ProjectItem[] }>("/api/review-tasks");
      reviewTasks.value = tasks.items || [];
    }
  } catch {
    isReviewer.value = false;
  }
  const typeData = await api<{ types: TypeItem[] }>("/api/types");
  types.value = typeData.types;
  await Promise.all([loadProjects(), loadTrash(), loadClients()]);
  const flowData = await api<{ items: FlowItem[] }>("/api/workspace/flows");
  flows.value = flowData.items || [];
  const env = await api<{ ready: boolean; node: string; python: string; ffmpeg: string; gpu: string }>("/api/env");
  envText.value = env.ready
    ? t("workbench.envReady", { gpu: env.gpu })
    : t("workbench.envWait", { node: env.node, python: env.python, ffmpeg: env.ffmpeg });
  try {
    const settings = await api<{ usable_models?: number; onboarding_done?: boolean }>("/api/settings");
    noModels.value = !(settings.usable_models || 0);
    if (noModels.value && !settings.onboarding_done) showGuide.value = true;
  } catch {
    /* 模型状态读不出来时不挡工作台 */
  }
});

function onGuideDone() {
  showGuide.value = false;
  noModels.value = false;
}
</script>
