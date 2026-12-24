<template>
  <main class="page">
    <section class="card">
      <div class="banner">
        <div>现在在：{{ audioMode ? "声音与译制" : "剪辑已有素材" }}</div>
        <div>系统：导入视频后做成可看的成片，停在看成片并确认。</div>
        <div>你现在只需要：选一个视频并导入。</div>
        <div>下一步：{{ audioMode ? "进入配音字幕台做校对和多语言字幕。" : "确认成片后才能导出。不能跳过成片确认。" }}</div>
      </div>
      <label>作品名称</label>
      <input v-model="name" placeholder="例如：客户已有成片" />
      <label>视频文件</label>
      <input type="file" accept="video/*" @change="onFile" />
      <p v-if="error" class="muted">{{ error }}</p>
      <button @click="submit" :disabled="busy || !file">{{ busy ? "正在导入" : "导入并做成可看成片" }}</button>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api/client";

const route = useRoute();
const router = useRouter();
const audioMode = computed(() => String(route.query.kind || "") === "audio");
const name = ref("");
const file = ref<File | null>(null);
const error = ref("");
const busy = ref(false);

function onFile(event: Event) {
  const input = event.target as HTMLInputElement;
  file.value = input.files?.[0] || null;
}

async function submit() {
  if (!file.value) return;
  error.value = "";
  busy.value = true;
  try {
    const created = await api<{ id: string }>("/api/projects", {
      method: "POST",
      body: JSON.stringify({
        name: name.value || file.value.name,
        kind: audioMode.value ? "audio" : "promo",
        subtype: audioMode.value ? "多语言" : "产品广告",
        idea: audioMode.value ? "声音与译制" : "剪辑已有素材",
        style: audioMode.value ? "声音与译制" : "商业文字动效",
        duration: 18,
        aspect: "16:9",
      }),
    });
    const body = new FormData();
    body.append("file", file.value);
    const res = await fetch(`/api/projects/${created.id}/import-media`, { method: "POST", body });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(String(data.detail || "素材没有导入成功"));
    }
    router.push(audioMode.value ? `/project/${created.id}/studio/voice` : "/project/" + created.id);
  } catch (err) {
    error.value = err instanceof Error ? err.message : "导入失败";
  } finally {
    busy.value = false;
  }
}
</script>
