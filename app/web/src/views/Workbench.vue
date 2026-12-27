<template>
  <main class="page wb-page">
    <FirstRunGuide v-if="showGuide" @done="onGuideDone" />

    <!-- 审阅人视角 -->
    <t-card v-if="isReviewer" class="wb-card" :bordered="false">
      <template #title>
        <span class="wb-card-title"><ViewListIcon size="18px" />{{ t("wb.reviewing") }}</span>
      </template>
      <t-alert theme="info" :message="t('wb.reviewerBanner')" />
      <p class="muted wb-muted-line">{{ t("wb.reviewingHint") }}</p>
      <t-empty v-if="!reviewTasks.length" :description="t('wb.reviewingEmpty')" />
      <t-list v-else :split="false" size="small">
        <t-list-item v-for="item in reviewTasks" :key="'rev-' + item.id">
          <div class="wb-row-main">
            <strong>{{ item.name }}</strong>
            <span class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ item.updated_at }}</span>
          </div>
          <template #action>
            <t-button variant="outline" size="small" @click="router.push(continuePath(item))">{{ t("wb.reviewingOpen") }}</t-button>
          </template>
        </t-list-item>
      </t-list>
    </t-card>

    <template v-else>
      <!-- 顶部：主操作区 + 陈景天对话 -->
      <div class="wb-hero">
        <t-card class="wb-card wb-hero-main" :bordered="false">
          <div class="wb-hero-content">
            <div class="wb-eyebrow">
              <AppIcon size="15px" />
              <span>{{ t("workbench.eyebrow") }}</span>
            </div>
            <h1>{{ t("workbench.title") }}</h1>
            <p class="wb-lead">{{ t("workbench.lead") }}</p>

            <div class="wb-alert-row">
              <t-alert
                :theme="envReady === false ? 'warning' : 'success'"
                :message="envText"
                class="wb-env-alert"
              />
              <t-alert v-if="noModels" theme="warning" :message="t('guide.noModelBanner')">
                <template #operation>
                  <t-button theme="default" variant="outline" size="small" @click="showGuide = true">{{ t("guide.openGuide") }}</t-button>
                </template>
              </t-alert>
            </div>

            <div class="wb-actions">
              <t-button theme="primary" size="large" class="wb-cta" @click="openOneClick">
                <template #icon><PlayCircleIcon /></template>
                {{ t("overview.oneClick") }}
              </t-button>
              <t-button theme="default" variant="outline" size="large" @click="goMode('custom')">
                <template #icon><LayersIcon /></template>
                {{ t("overview.customCombo") }}
              </t-button>
              <span class="wb-mode-hint">{{ t("wb.modeHint") }}</span>
            </div>

            <t-divider dashed class="wb-divider" />

            <div class="wb-quick-head">
              <span class="wb-section-label">{{ t("workbench.quickTitle") }}</span>
              <t-tooltip :content="t('wb.quickTrail') + '：' + quickTrail">
                <HelpCircleIcon size="14px" class="wb-help-icon" />
              </t-tooltip>
            </div>
            <div class="wb-quick-grid">
              <t-tooltip v-for="item in quickItems" :key="item.key" :content="item.hint">
                <t-button theme="default" variant="outline" class="wb-quick-btn" @click="item.action()">
                  <template #icon><component :is="item.icon" /></template>
                  {{ item.label }}
                </t-button>
              </t-tooltip>
            </div>
            <p class="wb-quick-trail">{{ t("wb.quickTrail") }}：{{ quickTrail }}</p>
          </div>
        </t-card>

        <div class="wb-side">
          <AgentChat @updated="onChatProject" />
        </div>
      </div>

      <!-- 选择作品类型 -->
      <t-card class="wb-card wb-types" :bordered="false">
        <template #title>
          <span class="wb-card-title"><ViewModuleIcon size="18px" />{{ t("workbench.typesTitle") }}</span>
        </template>
        <template #actions>
          <span class="muted wb-card-hint">{{ t("workbench.typesHint") }}</span>
        </template>
        <div class="type-grid">
          <button
            v-for="item in types"
            :key="item.id"
            type="button"
            class="type-card"
            :style="typeStyle(item.id)"
            @click="go(item)"
          >
            <span class="type-watermark" aria-hidden="true">{{ typeSeal(item.id) }}</span>
            <span class="type-top">
              <span class="type-badge"><component :is="typeMeta(item.id).icon" size="20px" /></span>
              <span class="type-arrow"><ArrowRightIcon size="16px" /></span>
            </span>
            <span class="type-name">{{ kindName(item.id, item.name) }}</span>
            <span class="type-chips">
              <t-tooltip :content="item.children.map(childName).join(' · ')">
                <span class="type-chip" v-for="name in shownChildren(item)" :key="name">{{ name }}</span>
              </t-tooltip>
              <span v-if="extraCount(item)" class="type-chip type-chip-more">+{{ extraCount(item) }}</span>
            </span>
            <span class="type-foot">
              <span class="type-count">{{ t("workbench.typesCount", { n: item.children.length }) }}</span>
              <span class="type-go">{{ t("workbench.typesStart") }}</span>
            </span>
          </button>
        </div>
      </t-card>

      <!-- 待我确认 / 进行中 -->
      <div class="wb-columns">
        <t-card class="wb-card" :bordered="false">
          <template #title>
            <span class="wb-card-title"><TimeIcon size="18px" />{{ t("wb.waiting") }}</span>
          </template>
          <template #actions>
            <t-tag v-if="waitingProjects.length" variant="light" theme="warning" size="small">{{ waitingProjects.length }}</t-tag>
          </template>
          <p class="muted wb-muted-line">{{ t("wb.waitingHint") }}</p>
          <t-empty v-if="!waitingProjects.length" :description="t('wb.waitingEmpty')" />
          <t-list v-else :split="false" size="small">
            <t-list-item v-for="item in waitingProjects" :key="'wait-' + item.id">
              <div class="wb-row-main">
                <strong>{{ item.name }}</strong>
                <span class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ t("wb.waitingFor", { name: item.waiting_for || "" }) }}</span>
              </div>
              <template #action>
                <t-button theme="primary" size="small" @click="router.push(continuePath(item))">
                  <template #icon><ArrowRightIcon /></template>
                  {{ t("workbench.continue") }}
                </t-button>
              </template>
            </t-list-item>
          </t-list>
        </t-card>

        <t-card class="wb-card" :bordered="false">
          <template #title>
            <span class="wb-card-title"><FilmIcon size="18px" />{{ t("wb.ongoing") }}</span>
          </template>
          <template #actions>
            <t-tag v-if="ongoingProjects.length" variant="light" theme="primary" size="small">{{ ongoingProjects.length }}</t-tag>
          </template>
          <p class="muted wb-muted-line">{{ t("wb.ongoingHint") }}</p>
          <t-empty v-if="!ongoingProjects.length" :description="t('wb.ongoingEmpty')" />
          <t-list v-else :split="false" size="small">
            <t-list-item v-for="item in ongoingProjects.slice(0, 8)" :key="'do-' + item.id">
              <div class="wb-row-main">
                <strong>{{ item.name }}</strong>
                <span class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ deliveryLabel(item.delivery_status) }}</span>
              </div>
              <template #action>
                <t-button variant="outline" size="small" @click="router.push(continuePath(item))">{{ t("workbench.continue") }}</t-button>
              </template>
            </t-list-item>
          </t-list>
        </t-card>
      </div>

      <!-- 按客户分组 -->
      <t-card class="wb-card" :bordered="false">
        <template #title>
          <span class="wb-card-title"><UsergroupIcon size="18px" />{{ t("wb.clients") }}</span>
        </template>
        <template #actions>
          <t-tag v-if="clientFilter" variant="light" theme="primary" size="small" closable @close="clientFilter = ''">
            {{ clientFilter }}
          </t-tag>
        </template>
        <p class="muted wb-muted-line">{{ t("wb.clientsHint") }}</p>
        <t-empty v-if="!clientGroups.length" :description="t('wb.clientsEmpty')" />
        <div v-else class="wb-chip-row">
          <t-check-tag
            v-for="group in clientGroups"
            :key="'cli-' + group.client"
            :checked="clientFilter === group.client"
            @change="(checked: boolean) => (clientFilter = checked ? group.client : '')"
          >
            {{ group.client }}（{{ group.count }}）
          </t-check-tag>
        </div>
      </t-card>

      <!-- 我的作品 -->
      <t-card class="wb-card wb-mine" :bordered="false">
        <template #title>
          <span class="wb-card-title"><FolderIcon size="18px" />{{ t("workbench.mine") }}</span>
        </template>
        <template #actions>
          <t-tag variant="light" theme="default" size="small">{{ visibleProjects.length }} / {{ activeProjects.length }}</t-tag>
        </template>
        <div class="wb-toolbar">
          <t-input v-model="search" :placeholder="t('wb.searchPh')" clearable class="wb-search-input">
            <template #prefix-icon><SearchIcon /></template>
          </t-input>
          <t-select v-model="kindFilter" :placeholder="t('workbench.filterAll')" clearable class="wb-filter-select">
            <t-option value="">{{ t("workbench.filterAll") }}</t-option>
            <t-option v-for="item in types" :key="item.id" :value="item.id">{{ kindName(item.id, item.name) }}</t-option>
          </t-select>
          <t-select v-model="statusFilter" :placeholder="t('wb.allStatus')" clearable class="wb-filter-select">
            <t-option value="">{{ t("wb.allStatus") }}</t-option>
            <t-option v-for="item in statusOptions" :key="item" :value="item">{{ item }}</t-option>
          </t-select>
          <t-select v-model="deliveryFilter" :placeholder="t('wb.allDelivery')" clearable class="wb-filter-select">
            <t-option value="">{{ t("wb.allDelivery") }}</t-option>
            <t-option value="制作中">{{ t("wb.delivery.making") }}</t-option>
            <t-option value="待客户确认">{{ t("wb.delivery.review") }}</t-option>
            <t-option value="已交付">{{ t("wb.delivery.delivered") }}</t-option>
          </t-select>
          <t-button
            v-if="search || kindFilter || statusFilter || deliveryFilter || clientFilter"
            variant="text"
            theme="default"
            size="small"
            @click="resetMineFilters"
          >
            {{ t("wb.clearFilters") }}
          </t-button>
        </div>

        <t-table
          v-if="visibleProjects.length"
          row-key="id"
          size="small"
          hover
          stripe
          :data="visibleProjects as unknown as TableRow[]"
          :columns="tableColumns"
          :sort="tableSort"
          :pagination="tablePagination"
          class="wb-table"
          @sort-change="onTableSortChange"
          @page-change="onTablePageChange"
        >
          <template #name="{ row }">
            <div class="wb-name-cell">
              <span class="wb-type-seal sm">{{ typeSeal(row.kind || "") }}</span>
              <div class="wb-row-main">
                <strong>{{ row.name }}</strong>
                <span v-if="row.waiting_for" class="muted">{{ t("wb.waitingFor", { name: row.waiting_for }) }}</span>
              </div>
            </div>
          </template>
          <template #kind="{ row }">
            <span>{{ kindName(row.kind || "", row.kind) }}</span>
            <span v-if="row.subtype" class="muted"> · {{ row.subtype }}</span>
          </template>
          <template #status="{ row }">
            <t-tag variant="light" theme="default" size="small">{{ row.status }}</t-tag>
          </template>
          <template #delivery_status="{ row }">
            <t-tag variant="light" :theme="deliveryTheme(row.delivery_status)" size="small">{{ deliveryLabel(row.delivery_status) }}</t-tag>
          </template>
          <template #client="{ row }">{{ row.client || t("wb.unfilled") }}</template>
          <template #deadline="{ row }">{{ row.deadline || t("wb.unfilled") }}</template>
          <template #updated_at="{ row }">
            <span class="muted">{{ row.updated_at }}</span>
          </template>
          <template #actions="{ row }">
            <div class="wb-row-actions">
              <t-button theme="primary" variant="outline" size="small" @click="router.push(continuePath(row))">{{ t("workbench.continue") }}</t-button>
              <t-tooltip :content="t('wb.archive')">
                <t-button variant="text" theme="default" size="small" @click="archiveProject(row.id, true)">
                  <template #icon><OutboxIcon /></template>
                </t-button>
              </t-tooltip>
              <t-tooltip :content="t('wb.toTrash')">
                <t-button variant="text" theme="danger" size="small" @click="moveToTrash(row.id)">
                  <template #icon><DeleteIcon /></template>
                </t-button>
              </t-tooltip>
            </div>
          </template>
        </t-table>
        <t-empty v-else :description="t('workbench.empty')" />
      </t-card>

      <!-- 我的流程 / 已归档 -->
      <div class="wb-columns">
        <t-card class="wb-card" :bordered="false">
          <template #title>
            <span class="wb-card-title"><LayersIcon size="18px" />{{ t("wb.flows") }}</span>
          </template>
          <t-empty v-if="!flows.length" :description="t('wb.flowsEmpty')" />
          <t-list v-else :split="false" size="small">
            <t-list-item v-for="item in flows" :key="item.id">
              <div class="wb-row-main">
                <strong>{{ item.name }}</strong>
                <span class="muted">{{ t("wb.flowMeta", { n: item.enabled.length }) }}</span>
              </div>
              <template #action>
                <t-button variant="outline" size="small" @click="startFlow(item)">{{ t("wb.startFlow") }}</t-button>
              </template>
            </t-list-item>
          </t-list>
        </t-card>

        <t-card class="wb-card" :bordered="false">
          <template #title>
            <span class="wb-card-title"><HistoryIcon size="18px" />{{ t("wb.archived") }}</span>
          </template>
          <template #actions>
            <t-tag v-if="archivedProjects.length" variant="light" theme="default" size="small">{{ archivedProjects.length }}</t-tag>
          </template>
          <p class="muted wb-muted-line">{{ t("wb.archivedHint") }}</p>
          <t-empty v-if="!archivedProjects.length" :description="t('wb.archivedEmpty')" />
          <t-list v-else :split="false" size="small">
            <t-list-item v-for="item in archivedProjects" :key="'arch-' + item.id">
              <div class="wb-row-main">
                <strong>{{ item.name }}</strong>
                <span class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ deliveryLabel(item.delivery_status) }} · {{ item.updated_at }}</span>
              </div>
              <template #action>
                <div class="wb-row-actions">
                  <t-button variant="outline" size="small" @click="router.push(continuePath(item))">{{ t("wb.view") }}</t-button>
                  <t-button variant="outline" size="small" @click="archiveProject(item.id, false)">{{ t("wb.unarchive") }}</t-button>
                </div>
              </template>
            </t-list-item>
          </t-list>
        </t-card>
      </div>

      <!-- 回收站 -->
      <t-card class="wb-card" id="trash" :bordered="false">
        <template #title>
          <span class="wb-card-title"><DeleteIcon size="18px" />{{ t("wb.trash") }}</span>
        </template>
        <template #actions>
          <t-tag v-if="trash.length" variant="light" theme="default" size="small">{{ trash.length }}</t-tag>
        </template>
        <p class="muted wb-muted-line">{{ t("wb.trashHint") }}</p>
        <t-empty v-if="!trash.length" :description="t('wb.trashEmpty')" />
        <t-list v-else :split="false" size="small">
          <t-list-item v-for="item in trash" :key="'trash-' + item.id">
            <div class="wb-row-main">
              <strong>{{ item.name }}</strong>
              <span class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ t("wb.deletedAt", { time: item.deleted_at }) }}</span>
            </div>
            <template #action>
              <div class="wb-row-actions">
                <t-button variant="outline" size="small" @click="restoreTrash(item.id)">{{ t("wb.restore") }}</t-button>
                <t-button theme="danger" variant="outline" size="small" @click="purgeTrash(item.id)">{{ t("wb.purge") }}</t-button>
              </div>
            </template>
          </t-list-item>
        </t-list>
      </t-card>
    </template>

    <ModelPickerDialog v-model:visible="oneClickOpen" @confirm="confirmOneClick" />
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch, type Component } from "vue";
import { useRouter } from "vue-router";
import {
  AppIcon,
  ArrowRightIcon,
  CutIcon,
  DeleteIcon,
  EditIcon,
  FilmIcon,
  FolderIcon,
  HelpCircleIcon,
  HistoryIcon,
  ImageIcon,
  LayersIcon,
  MobileIcon,
  OutboxIcon,
  PaletteIcon,
  PlayCircleIcon,
  SearchIcon,
  SoundIcon,
  TimeIcon,
  TranslateIcon,
  UsergroupIcon,
  VideoCameraIcon,
  VideoIcon,
  ViewListIcon,
  ViewModuleIcon,
} from "tdesign-icons-vue-next";
import type { PrimaryTableCol, TableSort } from "tdesign-vue-next";
import { api } from "../api/client";
import AgentChat from "../components/AgentChat.vue";
import ModelPickerDialog from "../components/ModelPickerDialog.vue";
import FirstRunGuide from "../components/FirstRunGuide.vue";
import { childName, kindName, t } from "../i18n";
import { confirmDialog, toastError } from "../ui";

type TableRow = Record<string, any>;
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
type QuickKey = "writer" | "promo" | "graphic" | "social" | "cut" | "multilang";

const SEALS: Record<string, string> = {
  drama: "剧",
  promo: "广",
  anime: "漫",
  graphic: "图",
  three: "3D",
  audio: "声",
  social: "社",
};

// 每种作品类型的图标与主题色，让类型卡片一眼能分开
const TYPE_META: Record<string, { icon: Component; tone: string; ink: string }> = {
  drama: { icon: FilmIcon, tone: "#e8eef7", ink: "#2f5d9e" },
  promo: { icon: VideoCameraIcon, tone: "#fdeee2", ink: "#b4622a" },
  anime: { icon: PlayCircleIcon, tone: "#f1e9fa", ink: "#7040b5" },
  graphic: { icon: PaletteIcon, tone: "#fdeaf0", ink: "#b83a68" },
  three: { icon: LayersIcon, tone: "#e4f1f5", ink: "#1f6d80" },
  audio: { icon: SoundIcon, tone: "#e9f4e8", ink: "#3f7d43" },
  social: { icon: MobileIcon, tone: "#f7f0e2", ink: "#8a6a1f" },
};

function typeMeta(id: string) {
  return TYPE_META[id] || { icon: AppIcon, tone: "#e7efe9", ink: "#1f4d3a" };
}

function typeStyle(id: string) {
  const meta = typeMeta(id);
  return { "--type-tone": meta.tone, "--type-ink": meta.ink };
}

const TYPE_CHIP_LIMIT = 3;

function shownChildren(item: TypeItem) {
  return item.children.slice(0, TYPE_CHIP_LIMIT).map(childName);
}

function extraCount(item: TypeItem) {
  return Math.max(0, item.children.length - TYPE_CHIP_LIMIT);
}

const router = useRouter();
const types = ref<TypeItem[]>([]);
const projects = ref<ProjectItem[]>([]);
const flows = ref<FlowItem[]>([]);
const trash = ref<TrashItem[]>([]);
const clientGroups = ref<{ client: string; count: number }[]>([]);
const envText = ref(t("workbench.envChecking"));
const envReady = ref<boolean | null>(null);
const showGuide = ref(false);
const noModels = ref(false);
const search = ref("");
const kindFilter = ref("");
const statusFilter = ref("");
const deliveryFilter = ref("");
const clientFilter = ref("");
const isReviewer = ref(false);
const reviewTasks = ref<ProjectItem[]>([]);
const oneClickOpen = ref(false);
const tableSort = ref<TableSort>({ sortBy: "updated_at", descending: true });
const tablePage = ref(1);
const tablePageSize = ref(8);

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

const tableColumns: PrimaryTableCol<TableRow>[] = [
  { colKey: "name", title: () => t("wb.col.name"), minWidth: 210, ellipsis: true },
  { colKey: "kind", title: () => t("wb.col.kind"), minWidth: 110, ellipsis: true },
  { colKey: "status", title: () => t("wb.col.status"), width: 108 },
  { colKey: "delivery_status", title: () => t("wb.col.delivery"), width: 110 },
  { colKey: "client", title: () => t("wb.col.client"), minWidth: 110, ellipsis: true },
  { colKey: "deadline", title: () => t("wb.col.deadline"), width: 116 },
  {
    colKey: "updated_at",
    title: () => t("wb.col.updated"),
    width: 160,
    sorter: (a, b) => String(a.updated_at || "").localeCompare(String(b.updated_at || "")),
    sortType: "all",
  },
  { colKey: "actions", title: () => t("wb.col.actions"), width: 112, fixed: "right" },
];

function typeSeal(id: string) {
  return SEALS[id] || "千";
}

const tablePagination = computed(() => ({
  current: tablePage.value,
  pageSize: tablePageSize.value,
  total: visibleProjects.value.length,
  showPageSize: true,
  pageSizeOptions: [8, 12, 20, 30],
  showJumper: false,
  totalContent: true,
}));

function onTablePageChange(pageInfo: { current?: number; pageSize?: number }) {
  if (pageInfo.current) tablePage.value = pageInfo.current;
  if (pageInfo.pageSize) {
    tablePageSize.value = pageInfo.pageSize;
    tablePage.value = 1;
  }
}

function onTableSortChange(sort: TableSort) {
  const info = Array.isArray(sort) ? sort[0] : sort;
  tableSort.value = info && info.sortBy ? info : [];
  tablePage.value = 1;
}

function deliveryLabel(value?: string) {
  const map: Record<string, string> = { "制作中": "wb.delivery.making", "待客户确认": "wb.delivery.review", "已交付": "wb.delivery.delivered" };
  const key = map[value || "制作中"] || "wb.delivery.making";
  const label = t(key);
  return label === key ? value || "" : label;
}

function deliveryTheme(value?: string): "default" | "warning" | "success" {
  if (value === "已交付") return "success";
  if (value === "待客户确认") return "warning";
  return "default";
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

const quickItems = computed<{ key: string; label: string; icon: Component; hint: string; action: () => void }[]>(() => [
  { key: "writer", label: t("workbench.writer"), icon: EditIcon, hint: quickHint("writer"), action: () => goQuick("writer") },
  { key: "promo", label: t("workbench.promo"), icon: VideoIcon, hint: quickHint("promo"), action: () => goQuick("promo") },
  { key: "graphic", label: t("workbench.graphic"), icon: ImageIcon, hint: quickHint("graphic"), action: () => goQuick("graphic") },
  { key: "social", label: t("workbench.social"), icon: MobileIcon, hint: quickHint("social"), action: () => goQuick("social") },
  { key: "cut", label: t("workbench.cut"), icon: CutIcon, hint: quickHint("cut"), action: () => goQuick("cut") },
  { key: "multilang", label: t("workbench.multilang"), icon: TranslateIcon, hint: quickHint("multilang"), action: () => goQuick("multilang") },
  { key: "templates", label: t("workbench.templates"), icon: PaletteIcon, hint: t("workbench.templates"), action: () => router.push("/templates") },
  { key: "assets", label: t("nav.assets"), icon: FolderIcon, hint: t("nav.assets"), action: () => router.push("/assets-library") },
]);

const quickTrail = computed(() => {
  const parts = [quickHint("writer"), quickHint("promo"), quickHint("cut"), quickHint("multilang")];
  return parts.join("；");
});

function resetMineFilters() {
  search.value = "";
  kindFilter.value = "";
  statusFilter.value = "";
  deliveryFilter.value = "";
  clientFilter.value = "";
  tablePage.value = 1;
}

watch([search, kindFilter, statusFilter, deliveryFilter, clientFilter], () => {
  tablePage.value = 1;
});

function goMode(mode: string) {
  router.push({ path: "/create", query: { kind: "promo", mode } });
}

function openOneClick() {
  oneClickOpen.value = true;
}

function confirmOneClick(overrides: Record<string, { preview: string; final: string }>) {
  try {
    if (Object.keys(overrides).length) sessionStorage.setItem("qianmu_oneclick_overrides", JSON.stringify(overrides));
    else sessionStorage.removeItem("qianmu_oneclick_overrides");
  } catch {
    /* 存不进就按默认走 */
  }
  router.push({ path: "/create", query: { kind: "promo", mode: "oneclick" } });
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
  envReady.value = Boolean(env.ready);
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

<style scoped>
.wb-page {
  --wb-line: #ece7db;
}
.wb-card {
  border-radius: 16px;
  border: 1px solid var(--wb-line);
  box-shadow: 0 8px 24px rgba(40, 32, 20, 0.05);
  margin-bottom: 18px;
}
.wb-card :deep(.t-card__header) {
  padding: 16px 20px 0;
}
.wb-card :deep(.t-card__body) {
  padding: 12px 20px 18px;
}
.wb-card-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 16px;
  font-weight: 700;
  color: var(--brand);
}
.wb-card-hint {
  font-size: 12.5px;
}
.wb-muted-line {
  margin: 0 0 10px;
  font-size: 12.5px;
}

/* 顶部主区 */
.wb-hero {
  display: grid;
  grid-template-columns: minmax(0, 1.25fr) minmax(320px, 0.85fr);
  gap: 18px;
  align-items: start;
  margin-bottom: 4px;
}
.wb-hero > * {
  min-width: 0;
}
.wb-hero-main {
  margin-bottom: 18px;
  border: 0;
  background:
    radial-gradient(480px 240px at 100% 0%, rgba(31, 77, 58, 0.12), transparent 68%),
    linear-gradient(135deg, #ffffff 0%, #fbfaf5 56%, #eef4ef 100%);
  box-shadow: 0 10px 30px rgba(31, 77, 58, 0.08);
  overflow: hidden;
}
.wb-hero-main :deep(.t-card__body) {
  padding: 28px 28px 24px;
}
.wb-hero-content {
  position: relative;
  z-index: 1;
}
.wb-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 12px;
  border-radius: 999px;
  border: 1px solid #d6e5db;
  background: rgba(255, 255, 255, 0.72);
  color: var(--brand);
  font-size: 11.5px;
  font-weight: 700;
  letter-spacing: 0.12em;
}
.wb-hero-main h1 {
  margin: 12px 0 6px;
  font-size: 32px;
  font-weight: 800;
  color: var(--brand);
  letter-spacing: 0.01em;
  line-height: 1.2;
}
.wb-lead {
  margin: 0 0 14px;
  max-width: 680px;
  font-size: 14px;
  color: var(--ink-2);
  line-height: 1.7;
}
.wb-alert-row {
  display: grid;
  gap: 8px;
  margin-bottom: 14px;
}
.wb-env-alert :deep(.t-alert__message) {
  font-size: 13px;
}
.wb-actions {
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  align-items: center;
  margin: 4px 0 8px;
}
.wb-cta {
  height: 46px;
  padding: 0 26px;
  font-size: 15px;
  font-weight: 600;
  border-radius: 12px;
  box-shadow: 0 10px 22px rgba(31, 77, 58, 0.24);
}
.wb-actions :deep(.t-button--variant-outline) {
  height: 46px;
  padding: 0 20px;
  border-radius: 12px;
}
.wb-mode-hint {
  margin-left: 4px;
  font-size: 12.5px;
  color: var(--muted);
  max-width: 460px;
  line-height: 1.55;
}
.wb-divider {
  margin: 10px 0 12px;
}
.wb-quick-head {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 8px;
}
.wb-section-label {
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: var(--muted);
  text-transform: uppercase;
}
.wb-help-icon {
  color: var(--muted);
  cursor: help;
}
.wb-quick-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
}
.wb-quick-btn {
  width: 100%;
  justify-content: flex-start;
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.8);
  color: var(--ink-2);
  border-color: var(--wb-line);
  font-weight: 500;
  height: 36px;
}
.wb-quick-btn:hover {
  background: #fff;
  color: var(--brand);
  border-color: rgba(31, 77, 58, 0.35);
}
.wb-quick-trail {
  margin: 10px 0 0;
  font-size: 12px;
  color: var(--muted);
  line-height: 1.6;
}
.wb-side {
  margin-bottom: 0;
}

/* 作品类型 */
.wb-types :deep(.t-card__body) {
  padding-top: 12px;
  padding-bottom: 18px;
}
.type-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}
.type-card {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
  min-height: 168px;
  text-align: left;
  overflow: hidden;
  background: #fff;
  color: var(--ink);
  border: 1px solid var(--wb-line);
  border-radius: 16px;
  padding: 16px 16px 14px;
  font-weight: 400;
  box-shadow: 0 1px 2px rgba(40, 32, 20, 0.04);
  transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
}
.type-card::before {
  content: "";
  position: absolute;
  inset: 0 auto 0 0;
  width: 3px;
  background: var(--type-ink, var(--brand));
  opacity: 0.85;
}
.type-card:hover {
  background: #fff;
  color: var(--ink);
  border-color: var(--type-ink, var(--brand));
  transform: translateY(-3px);
  box-shadow: 0 14px 28px rgba(40, 32, 20, 0.1);
}
.type-watermark {
  position: absolute;
  right: 10px;
  top: 6px;
  font-size: 44px;
  font-weight: 800;
  line-height: 1;
  color: var(--type-tone, var(--brand-soft));
  letter-spacing: 0;
  user-select: none;
  pointer-events: none;
}
.type-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  margin-bottom: 2px;
}
.type-badge {
  width: 42px;
  height: 42px;
  border-radius: 13px;
  display: grid;
  place-items: center;
  background: var(--type-tone, var(--brand-soft));
  color: var(--type-ink, var(--brand));
  flex-shrink: 0;
  transition: transform 0.2s ease;
}
.type-card:hover .type-badge {
  transform: scale(1.06) rotate(-3deg);
}
.type-arrow {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  color: #a8b0a8;
  background: var(--surface-2);
  transition: transform 0.2s ease, color 0.2s ease, background-color 0.2s ease;
}
.type-card:hover .type-arrow {
  transform: translateX(3px);
  color: #fff;
  background: var(--type-ink, var(--brand));
}
.wb-type-seal {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: var(--brand-soft);
  color: var(--brand);
  display: grid;
  place-items: center;
  font-size: 12px;
  font-weight: 700;
  flex-shrink: 0;
}
.type-name {
  position: relative;
  font-size: 15.5px;
  font-weight: 700;
  color: var(--ink);
  letter-spacing: 0.01em;
}
.type-chips {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}
.type-chip {
  display: inline-flex;
  align-items: center;
  padding: 2px 9px;
  border-radius: 999px;
  border: 1px solid var(--wb-line);
  background: var(--surface-2);
  color: var(--ink-2);
  font-size: 11.5px;
  line-height: 1.7;
  white-space: nowrap;
}
.type-chip-more {
  color: var(--muted);
  background: #fff;
  border-style: dashed;
}
.type-foot {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  margin-top: auto;
  padding-top: 10px;
  border-top: 1px dashed var(--wb-line);
}
.type-count {
  font-size: 11.5px;
  color: var(--muted);
}
.type-go {
  display: inline-flex;
  align-items: center;
  font-size: 12px;
  font-weight: 600;
  color: var(--type-ink, var(--brand));
  opacity: 0.75;
  transition: opacity 0.2s ease;
}
.type-card:hover .type-go {
  opacity: 1;
}

/* 两栏卡片 */
.wb-columns {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}
.wb-columns > .wb-card {
  margin-bottom: 18px;
}
.wb-row-main {
  display: grid;
  gap: 2px;
  min-width: 0;
  flex: 1;
}
.wb-row-actions {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex-wrap: nowrap;
}

/* 我的作品 */
.wb-toolbar {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  align-items: center;
  margin-bottom: 12px;
}
.wb-search-input {
  width: 240px;
}
.wb-filter-select {
  width: 150px;
}
.wb-table {
  border: 1px solid var(--wb-line);
  border-radius: 12px;
  overflow: hidden;
}
.wb-table :deep(.t-table__header th) {
  background: #faf8f3;
  font-size: 12px;
  font-weight: 600;
  color: #5f685f;
  white-space: nowrap;
}
.wb-table :deep(.t-table__row td) {
  font-size: 13px;
}
.wb-name-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
.wb-name-cell strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.wb-chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

@media (max-width: 1180px) {
  .wb-hero {
    grid-template-columns: minmax(0, 1fr);
  }
  .wb-quick-grid {
    grid-template-columns: repeat(auto-fill, minmax(132px, 1fr));
  }
  .type-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
@media (max-width: 900px) {
  .wb-columns {
    grid-template-columns: 1fr;
  }
  .wb-columns > .wb-card {
    margin-bottom: 18px;
  }
}
@media (max-width: 760px) {
  .type-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .wb-search-input,
  .wb-filter-select {
    width: 100%;
  }
}
</style>
