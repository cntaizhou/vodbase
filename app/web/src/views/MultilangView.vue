<template>
  <main class="page">
    <section class="card">
      <h1>多语言版本</h1>
      <p class="muted">选一部已有作品，进入配音字幕台。校对字幕后，可以翻译成所选语言并另写单独的 SRT 字幕文件。外语配音和克隆音色后面再接。</p>
      <p class="muted">还没有作品时，可以从工作台「开始创作」或「声音与译制」导入已有视频。</p>
      <p v-if="error" class="muted">{{ error }}</p>
      <p v-if="!loading && !projects.length" class="muted">还没有作品。</p>
      <div v-for="item in projects" :key="item.id" class="row" style="justify-content: space-between; margin: 8px 0">
        <div>
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ kindName(item.kind || "", item.kind) }} · {{ item.status }} · {{ item.updated_at }}</div>
        </div>
        <router-link class="btn" :to="'/project/' + item.id + '/studio/voice'">进入配音字幕台</router-link>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../api/client";
import { kindName } from "../i18n";

type ProjectItem = { id: string; name: string; kind?: string; status: string; updated_at: string };

const projects = ref<ProjectItem[]>([]);
const loading = ref(true);
const error = ref("");

onMounted(async () => {
  try {
    projects.value = await api<ProjectItem[]>("/api/projects");
  } catch (err) {
    error.value = err instanceof Error ? err.message : "作品列表没有读出来";
  } finally {
    loading.value = false;
  }
});
</script>
