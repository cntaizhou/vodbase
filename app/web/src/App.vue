<template>
  <div class="app-shell">
    <header class="topbar-shell" v-if="!onLogin">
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
          <router-link v-if="isAdmin" to="/models" active-class="active">{{ t("nav.models") }}</router-link>
          <router-link v-if="isAdmin" to="/settings#postiz">{{ t("nav.publish") }}</router-link>
          <router-link to="/settings" active-class="active">{{ t("nav.settings") }}</router-link>
        </nav>
        <div class="top-actions">
          <t-tag v-if="me" variant="light" theme="default" class="status-pill" :title="meTitle">{{ me.username }} · {{ roleLabel }}</t-tag>
          <t-button variant="outline" class="bell" @click="panelOpen = !panelOpen">
            {{ t("top.notifications") }}<span v-if="unread" class="bell-count">{{ unread }}</span>
          </t-button>
          <t-button variant="outline" @click="toggleLang">{{ isEnglish() ? t("lang.zh") : t("lang.en") }}</t-button>
          <t-button v-if="me" variant="outline" @click="logout">{{ t("auth.logout") }}</t-button>
        </div>
      </div>
      <div class="status-bar">
        <t-tag v-if="status" variant="light" theme="default" class="status-pill" :title="status.local_url || ''">
          {{ t("top.local", { url: status.local_url || "127.0.0.1" }) }}
        </t-tag>
        <t-tag v-if="status" variant="light" :theme="status.env?.ready ? 'success' : 'warning'" class="status-pill">
          {{ status.env?.ready ? t("top.envReady") : t("top.envWait") }}
        </t-tag>
        <t-tag v-if="status" variant="light" :theme="status.gpu_in_use === true ? 'success' : 'default'" class="status-pill" :title="status.gpu_detail || ''">
          {{ gpuText }}
        </t-tag>
        <t-tag v-if="status" variant="light" theme="default" class="status-pill">
          {{ t("top.disk") }} <NumberFlow :value="status.disk?.free_mb ?? 0" :format="{ maximumFractionDigits: 0 }" /> MB
        </t-tag>
        <t-tag v-for="url in status?.lan_urls || []" :key="url" variant="light" theme="default" class="status-pill" :title="url">
          {{ t("top.lan") }} {{ url }}
        </t-tag>
        <t-tag v-if="status" variant="light" theme="default" class="status-pill">
          {{ t("top.costLimit") }} {{ status.cost_limit === null || status.cost_limit === undefined ? t("top.costUnset") : status.cost_limit + " " + t("top.yuan") }}
        </t-tag>
        <t-tag v-if="status" variant="light" :theme="(status.usable_models || 0) > 0 ? 'success' : 'warning'" class="status-pill">
          {{ (status.usable_models || 0) > 0 ? t("top.models", { n: status.usable_models || 0 }) : t("top.noModels") }}
        </t-tag>
      </div>
    </header>
    <div v-if="panelOpen" class="notify-panel card">
      <div class="row" style="justify-content: space-between">
        <strong>{{ t("notify.title") }}</strong>
        <t-button variant="outline" size="small" @click="readAll">{{ t("notify.readAll") }}</t-button>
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
          <t-tag variant="light" size="small" :theme="item.kind === 'success' ? 'success' : 'warning'">{{ item.kind === "success" ? t("notify.done") : t("notify.failed") }}</t-tag>
          <span class="muted">{{ item.created_at }}</span>
        </div>
        <div>{{ item.title }}</div>
        <div class="muted">{{ item.body }}</div>
      </div>
      <router-link class="muted" to="/notifications" @click="panelOpen = false">{{ t("notify.viewAll") }}</router-link>
    </div>
    <router-view />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import NumberFlow from "@number-flow/vue";
import { api } from "./api/client";
import { isEnglish, setLanguage, t } from "./i18n";
import { toastError, toastOk } from "./ui";

type Status = {
  env?: { ready?: boolean; gpu?: string; gpu_detail?: string };
  disk?: { free_mb?: number };
  cost_limit?: number | null;
  local_url?: string;
  lan_urls?: string[];
  listen_host?: string;
  public_note?: string;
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

type Me = { id: string; username: string; role: string; display_name?: string; email?: string; avatar?: string };
const router = useRouter();
const route = useRoute();
const onLogin = computed(() => route.path === "/login");
const me = ref<Me | null>(null);
const isAdmin = computed(() => me.value?.role === "admin");
const roleLabel = computed(() => (isAdmin.value ? t("auth.roleAdmin") : t("auth.roleUser")));
const meTitle = computed(() => {
  const item = me.value;
  if (!item) return "";
  return [item.display_name && item.display_name !== item.username ? item.display_name : "", item.email || ""].filter(Boolean).join(" · ") || item.username;
});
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
        if (item.kind === "success") toastOk(item.title, item.body);
        else toastError(item.title, item.body);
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

async function logout() {
  try {
    await fetch("/api/auth/logout", { method: "POST" });
  } catch {
    /* 退出登录失败时仍然回到登录页 */
  }
  window.location.assign("/login");
}

onMounted(async () => {
  let authData: { authenticated?: boolean; account?: Me } = {};
  try {
    authData = await api<{ authenticated?: boolean; account?: Me }>("/api/auth/me");
  } catch {
    return;
  }
  if (!authData.authenticated) return;
  me.value = authData.account || null;
  let data: { language?: string } = {};
  try {
    data = await api<{ language?: string }>("/api/settings");
  } catch {
    /* 设置读取失败不挡页面 */
  }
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
