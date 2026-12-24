<template>
  <main class="page">
    <AgentChat @updated="onChatProject" />
    <section class="card">
      <div class="banner">{{ envText }}</div>
      <h1>开始创作</h1>
      <p class="muted">先选作品类型。这一期可进入宣传广告、微短剧、海报和连环画。回改已确认剧本后要重新确认。看成片时可以按时间码写修改意见。</p>
      <div class="grid six">
        <button v-for="item in types" :key="item.id" class="card" @click="go(item)">
          {{ item.name }}
          <div class="muted">{{ item.children.join("、") }}</div>
        </button>
      </div>
      <div class="row" style="margin-top: 14px">
        <button class="secondary" @click="goKind('promo')">编剧</button>
        <button class="secondary" @click="goKind('promo')">宣传广告</button>
        <button class="secondary" @click="goKind('graphic')">海报和连环画</button>
        <button class="secondary" @click="router.push('/cut')">剪辑已有素材</button>
        <button class="secondary" disabled>多语言版本（后面再做）</button>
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
import AgentChat from "../components/AgentChat.vue";

type TypeItem = { id: string; name: string; children: string[]; phase1: boolean };
type ProjectItem = { id: string; name: string; status: string; updated_at: string };

const router = useRouter();
const types = ref<TypeItem[]>([]);
const projects = ref<ProjectItem[]>([]);
const envText = ref("正在检查环境…");

function go(item: TypeItem) {
  router.push({ path: "/create", query: { kind: item.id } });
}

function goKind(kind: string) {
  router.push({ path: "/create", query: { kind } });
}

function onChatProject(id: string) {
  if (id) router.push("/project/" + id);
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
