<template>
  <main class="page narrow">
    <div class="page-head">
      <div>
        <h1>{{ t("multi.title") }}</h1>
        <p class="muted">{{ t("multi.lead") }}</p>
      </div>
    </div>
    <section class="card">
      <p class="muted">{{ t("multi.leadEmpty") }}</p>
      <p v-if="error" class="muted">{{ error }}</p>
      <p v-if="!loading && !projects.length" class="muted">{{ t("multi.empty") }}</p>
      <div v-for="item in projects" :key="item.id" class="row" style="justify-content: space-between; margin: 8px 0">
        <div>
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ item.updated_at }}</div>
        </div>
        <div class="row">
          <router-link class="btn" :to="'/project/' + item.id + '/studio/export?focus=lang'">{{ t("multi.open") }}</router-link>
          <router-link class="btn secondary" :to="'/project/' + item.id + '/studio/voice'">{{ t("station.voice") }}</router-link>
        </div>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../api/client";
import { kindName, t } from "../i18n";

type ProjectItem = { id: string; name: string; kind?: string; status: string; updated_at: string };

const projects = ref<ProjectItem[]>([]);
const loading = ref(true);
const error = ref("");

onMounted(async () => {
  try {
    projects.value = await api<ProjectItem[]>("/api/projects");
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    loading.value = false;
  }
});
</script>
