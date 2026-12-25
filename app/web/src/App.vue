<template>
  <div class="app-shell">
    <header class="topbar-shell">
      <div class="topbar-inner">
        <router-link to="/" class="brand-wrap">
          <span class="brand-seal">千</span>
          <span class="brand-text">
            <strong class="brand">{{ t("brand") }}</strong>
            <span class="brand-sub">{{ t("phase") }}</span>
          </span>
        </router-link>
        <nav class="top-nav">
          <router-link to="/" active-class="" exact-active-class="active">{{ t("nav.workbench") }}</router-link>
          <router-link to="/assets-library" active-class="active">{{ t("nav.assets") }}</router-link>
          <router-link to="/usage" active-class="active">{{ t("nav.usage") }}</router-link>
          <router-link to="/ops" active-class="active">{{ t("nav.ops") }}</router-link>
          <router-link to="/templates" active-class="active">{{ t("nav.templates") }}</router-link>
          <router-link to="/models" active-class="active">{{ t("nav.models") }}</router-link>
          <router-link to="/settings#postiz">{{ t("nav.publish") }}</router-link>
          <router-link to="/settings" active-class="active">{{ t("nav.settings") }}</router-link>
        </nav>
        <div class="top-actions">
          <button class="secondary bell" type="button" @click="panelOpen = !panelOpen">
            {{ t("top.notifications") }}<span v-if="unread" class="bell-count">{{ unread }}</span>
          </button>
          <button class="secondary" @click="toggleLang">{{ isEnglish() ? t("lang.zh") : t("lang.en") }}</button>
        </div>
      </div>
      <div class="status-bar">
        <span v-if="status" class="status-pill" :title="status.local_url || ''">
          {{ t("top.local", { url: status.local_url || "127.0.0.1" }) }}
        </span>
        <span v-if="status" class="status-pill" :class="status.env?.ready ? 'ok' : 'wait'">
          {{ status.env?.ready ? t("top.envReady") : t("top.envWait") }}
        </span>
        <span v-if="status" class="status-pill" :class="gpuPillClass" :title="status.gpu_detail || ''">
          {{ gpuText }}
        </span>
        <span v-if="status" class="status-pill">
          {{ t("top.disk") }} <NumberFlow :value="status.disk?.free_mb ?? 0" :format="{ maximumFractionDigits: 0 }" /> MB
        </span>
        <span v-if="status" class="status-pill">
          {{ t("top.costLimit") }} {{ status.cost_limit === null || status.cost_limit === undefined ? t("top.costUnset") : status.cost_limit + " " + t("top.yuan") }}
        </span>
        <span v-if="status" class="status-pill" :class="(status.usable_models || 0) > 0 ? 'ok' : 'wait'">
          {{ (status.usable_models || 0) > 0 ? t("top.models", { n: status.usable_models || 0 }) : t("top.noModels") }}
        </span>
      </div>
    </header>
    <div v-if="panelOpen" class="notify-panel card">
      <div class="row" style="justify-content: space-between">
        <strong>{{ t("notify.title") }}</strong>
        <button class="secondary small" type="button" @click="readAll">{{ t("notify.readAll") }}</button>
      </div>
      <p v-if="!notifications.length" class="muted">{{ t("notify.emptyShort") }}</p>
      <div
        v-for="item in notifications"
        :key="item.id"
        class="notify-item"
        :class="{ unread: !item.is_read }"
        @click="openNotification(item)"
      >
        <div class="row" style="justify-content: space-between">
          <span class="status-pill" :class="item.kind === 'success' ? 'ok' : 'wait'">{{ item.kind === "success" ? t("notify.done") : t("notify.failed") }}</span>
          <span class="muted">{{ item.created_at }}</span>
        </div>
        <div>{{ item.title }}</div>
        <div class="muted">{{ item.body }}</div>
      </div>
      <router-link class="muted" to="/notifications" @click="panelOpen = false">{{ t("notify.viewAll") }}</router-link>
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
  usable_models?: number;
  usable_text_models?: number;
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
  if (status.value.gpu_in_use === true) return t("top.gpuBusy");
  if (status.value.gpu_in_use === false) return t("top.gpuIdle");
  return t("top.gpuNone");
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
