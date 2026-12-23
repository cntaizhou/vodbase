<template>
  <main class="page">
    <section class="card">
      <div class="banner">{{ envText }}</div>
      <h1>开始创作</h1>
      <p class="muted">先选作品类型。这一期可进入宣传广告和微短剧。正式配音前先试听并锁定音色，字幕校对确认后才烧进画面。</p>
      <div class="grid six">
        <button v-for="item in types" :key="item.id" class="card" @click="go(item)">
          {{ item.name }}
          <div class="muted">{{ item.children.join("、") }}</div>
        </button>
      </div>
    </section>
    <section class="card">
      <h2>我的作品</h2>
      <p v-if="!projects.length" class="muted">还没有作品。</p>
      <div v-for="item in projects" :key="item.id" class="row" style="justify-content: space-between; margin: 8px 0">
        <div>
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ item.status }} · {{ item.updated_at }}</div>
        </div>
        <router-link class="btn" :to="'/project/' + item.id">继续</router-link>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api } from "../api/client";

type TypeItem = { id: string; name: string; children: string[]; phase1: boolean };
type ProjectItem = { id: string; name: string; status: string; updated_at: string };

const router = useRouter();
const types = ref<TypeItem[]>([]);
const projects = ref<ProjectItem[]>([]);
const envText = ref("正在检查环境…");

function go(item: TypeItem) {
  router.push({ path: "/create", query: { kind: item.id } });
}

onMounted(async () => {
  const typeData = await api<{ types: TypeItem[] }>("/api/types");
  types.value = typeData.types;
  projects.value = await api<ProjectItem[]>("/api/projects");
  const env = await api<{ ready: boolean; node: string; python: string; ffmpeg: string; gpu: string }>("/api/env");
  envText.value = env.ready
    ? `环境已就绪。显卡${env.gpu}。`
    : `环境未就绪。Node ${env.node}；Python ${env.python}；FFmpeg ${env.ffmpeg}`;
});
</script>
