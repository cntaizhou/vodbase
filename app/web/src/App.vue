<template>
  <div>
    <header class="page topbar">
      <div>
        <strong class="brand">{{ t("brand") }}</strong>
        <div class="muted">{{ t("phase") }}</div>
      </div>
      <div class="row">
        <span v-if="status" class="status-pill" :class="status.env?.ready ? 'ok' : 'wait'">
          环境{{ status.env?.ready ? "就绪" : "待补齐" }}
        </span>
        <span v-if="status" class="status-pill">磁盘剩余 {{ status.disk?.free_mb ?? "?" }} MB</span>
        <span v-if="status" class="status-pill">
          费用上限 {{ status.cost_limit === null || status.cost_limit === undefined ? "未设" : status.cost_limit + " 元" }}
        </span>
      </div>
      <nav class="row">
        <router-link to="/">{{ t("nav.workbench") }}</router-link>
        <router-link to="/templates">{{ t("nav.templates") }}</router-link>
        <router-link to="/models">{{ t("nav.models") }}</router-link>
        <router-link to="/settings">{{ t("nav.settings") }}</router-link>
        <button class="secondary" @click="toggleLang">{{ isEnglish() ? t("lang.zh") : t("lang.en") }}</button>
      </nav>
    </header>
    <router-view />
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from "vue";
import { api } from "./api/client";
import { isEnglish, setLanguage, t } from "./i18n";

type Status = {
  env?: { ready?: boolean };
  disk?: { free_mb?: number };
  cost_limit?: number | null;
};

const status = ref<Status | null>(null);
let timer: number | undefined;

async function loadStatus() {
  try {
    status.value = await api<Status>("/api/status");
  } catch {
    /* 状态摘要失败不挡住页面 */
  }
}

async function toggleLang() {
  const next = isEnglish() ? "zh-CN" : "en";
  setLanguage(next);
  await api("/api/settings", { method: "POST", body: JSON.stringify({ language: next }) });
}

onMounted(async () => {
  const data = await api<{ language?: string }>("/api/settings");
  setLanguage(data.language || "zh-CN");
  await loadStatus();
  timer = window.setInterval(() => {
    void loadStatus();
  }, 15000);
});
onUnmounted(() => {
  if (timer) window.clearInterval(timer);
});
</script>
