<template>
  <div>
    <header class="page topbar">
      <div>
        <strong class="brand">{{ t("brand") }}</strong>
        <div class="muted">{{ t("phase") }}</div>
      </div>
      <div class="row">
        <span v-if="status" class="status-pill" :title="status.local_url || ''">
          本机地址 {{ status.local_url || "127.0.0.1" }}
        </span>
        <span v-if="status" class="status-pill" :class="status.env?.ready ? 'ok' : 'wait'">
          环境{{ status.env?.ready ? "就绪" : "待补齐" }}
        </span>
        <span v-if="status" class="status-pill" :class="gpuPillClass" :title="status.gpu_detail || ''">
          {{ gpuText }}
        </span>
        <span v-if="status" class="status-pill">
          磁盘剩余 <NumberFlow :value="status.disk?.free_mb ?? 0" :format="{ maximumFractionDigits: 0 }" /> MB
        </span>
        <span v-if="status" class="status-pill">
          费用上限 {{ status.cost_limit === null || status.cost_limit === undefined ? "未设" : status.cost_limit + " 元" }}
        </span>
      </div>
      <nav class="row">
        <router-link to="/">{{ t("nav.workbench") }}</router-link>
        <router-link to="/assets-library">资产库</router-link>
        <router-link to="/usage">用量与费用</router-link>
        <router-link to="/templates">{{ t("nav.templates") }}</router-link>
        <router-link to="/models">{{ t("nav.models") }}</router-link>
        <router-link to="/settings">{{ t("nav.settings") }}</router-link>
        <button class="secondary bell" type="button" @click="panelOpen = !panelOpen">
          通知<span v-if="unread" class="bell-count">{{ unread }}</span>
        </button>
        <button class="secondary" @click="toggleLang">{{ isEnglish() ? t("lang.zh") : t("lang.en") }}</button>
      </nav>
    </header>
    <div v-if="panelOpen" class="notify-panel card">
      <div class="row" style="justify-content: space-between">
        <strong>通知</strong>
        <button class="secondary" type="button" @click="readAll">全部已读</button>
      </div>
      <p v-if="!notifications.length" class="muted">还没有通知。长任务完成或失败时会在这里留下记录。</p>
      <div
        v-for="item in notifications"
        :key="item.id"
        class="notify-item"
        :class="{ unread: !item.is_read }"
        @click="openNotification(item)"
      >
        <div class="row" style="justify-content: space-between">
          <span class="status-pill" :class="item.kind === 'success' ? 'ok' : 'wait'">{{ item.kind === "success" ? "完成" : "失败" }}</span>
          <span class="muted">{{ item.created_at }}</span>
        </div>
        <div>{{ item.title }}</div>
        <div class="muted">{{ item.body }}</div>
      </div>
    </div>
    <router-view />
    <Toaster position="top-right" :duration="4500" />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRouter } from "vue-router";
import { Toaster, toast } from "vue-sonner";
import "vue-sonner/style.css";
import NumberFlow from "@number-flow/vue";
import { api } from "./api/client";
import { isEnglish, setLanguage, t } from "./i18n";

type Status = {
  env?: { ready?: boolean; gpu?: string; gpu_detail?: string };
  disk?: { free_mb?: number };
  cost_limit?: number | null;
  local_url?: string;
  gpu_in_use?: boolean | null;
  gpu_detail?: string;
};
type NotificationItem = {
  id: number;
  kind: string;
  title: string;
  body: string;
  target: string;
  project_id: string;
  is_read: number;
  created_at: string;
};

const router = useRouter();
const status = ref<Status | null>(null);
const notifications = ref<NotificationItem[]>([]);
const unread = ref(0);
const panelOpen = ref(false);
const seen = ref<number>(0);
const gpuText = computed(() => {
  if (!status.value) return "";
  if (status.value.gpu_in_use === true) return "显卡正在用";
  if (status.value.gpu_in_use === false) return "显卡没有在用";
  return "未检测到显卡";
});
const gpuPillClass = computed(() => (status.value?.gpu_in_use === true ? "ok" : ""));
let timer: number | undefined;
let notifyTimer: number | undefined;

async function loadStatus() {
  try {
    status.value = await api<Status>("/api/status");
  } catch {
    /* 状态摘要失败不挡住页面 */
  }
}

async function loadNotifications(announce = false) {
  try {
    const data = await api<{ items: NotificationItem[]; unread: number }>("/api/notifications");
    const items = data.items || [];
    notifications.value = items;
    unread.value = data.unread || 0;
    if (announce) {
      const fresh = items.filter((item) => item.id > seen.value && !item.is_read).sort((a, b) => a.id - b.id);
      for (const item of fresh) {
        if (item.kind === "success") toast.success(item.title, { description: item.body });
        else toast.error(item.title, { description: item.body });
      }
    }
    if (items.length) seen.value = Math.max(seen.value, ...items.map((item) => item.id));
  } catch {
    /* 通知读取失败不挡住页面 */
  }
}

async function readAll() {
  await api("/api/notifications/read-all", { method: "POST" });
  await loadNotifications(false);
}

async function openNotification(item: NotificationItem) {
  if (!item.is_read) await api(`/api/notifications/${item.id}/read`, { method: "POST" });
  panelOpen.value = false;
  await loadNotifications(false);
  if (item.target) router.push(item.target);
}

async function toggleLang() {
  const next = isEnglish() ? "zh-CN" : "en";
  setLanguage(next);
  await api("/api/settings", { method: "POST", body: JSON.stringify({ language: next }) });
}

onMounted(async () => {
  const data = await api<{ language?: string }>("/api/settings");
  setLanguage(data.language || "zh-CN");
  await Promise.all([loadStatus(), loadNotifications(false)]);
  timer = window.setInterval(() => {
    void loadStatus();
  }, 15000);
  notifyTimer = window.setInterval(() => {
    void loadNotifications(true);
  }, 5000);
});
onUnmounted(() => {
  if (timer) window.clearInterval(timer);
  if (notifyTimer) window.clearInterval(notifyTimer);
});
</script>
