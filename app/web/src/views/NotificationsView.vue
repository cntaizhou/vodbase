<template>
  <main class="page">
    <section class="card">
      <div class="row" style="justify-content: space-between">
        <h1>{{ t("notify.title") }}</h1>
        <div class="row">
          <button class="secondary" type="button" @click="load">{{ t("common.refresh") }}</button>
          <button class="secondary" type="button" :disabled="!unread" @click="readAll">{{ t("notify.readAll") }}</button>
          <router-link class="btn secondary" to="/settings">{{ t("notify.backSettings") }}</router-link>
        </div>
      </div>
      <p class="muted">{{ t("notify.lead") }}</p>
      <p v-if="error" class="muted">{{ error }}</p>
      <p v-if="!items.length" class="muted">{{ t("notify.empty") }}</p>
      <div v-for="item in items" :key="item.id" class="card" style="margin-top: 8px; cursor: pointer" @click="open(item)">
        <div class="row" style="justify-content: space-between">
          <span class="status-pill" :class="item.kind === 'success' ? 'ok' : 'wait'">{{ item.kind === "success" ? t("notify.done") : t("notify.failed") }}</span>
          <span class="muted">{{ item.created_at }}<span v-if="!item.is_read"> · {{ t("notify.unread") }}</span></span>
        </div>
        <div>{{ item.title }}</div>
        <div class="muted">{{ item.body }}</div>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api } from "../api/client";
import { t } from "../i18n";

type NotifyItem = { id: number; kind: string; title: string; body: string; target: string; project_id: string; is_read: number; created_at: string };

const router = useRouter();
const items = ref<NotifyItem[]>([]);
const unread = ref(0);
const error = ref("");

async function load() {
  error.value = "";
  try {
    const data = await api<{ items: NotifyItem[]; unread: number }>("/api/notifications");
    items.value = data.items || [];
    unread.value = data.unread || 0;
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
}

async function readAll() {
  await api("/api/notifications/read-all", { method: "POST" });
  await load();
}

async function open(item: NotifyItem) {
  if (!item.is_read) await api(`/api/notifications/${item.id}/read`, { method: "POST" });
  await load();
  if (item.target) router.push(item.target);
}

onMounted(load);
</script>
