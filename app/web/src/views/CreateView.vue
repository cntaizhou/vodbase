<template>
  <main class="page">
    <section class="card">
      <h1>开始</h1>
      <p>现在在第 1 步。请选择具体作品并写下想法。</p>
      <label>作品类型</label>
      <select v-model="typeId" @change="onTypeChange">
        <option v-for="item in types" :key="item.id" :value="item.id">{{ item.name }}</option>
      </select>
      <p class="muted">具体作品：{{ current?.children.join("、") }}</p>
      <label>具体作品</label>
      <select v-model="subtype">
        <option v-for="item in current?.children || []" :key="item" :value="item">{{ item }}</option>
      </select>
      <p v-if="!canEnter" class="muted">这一类作品放到后面再做。这一期先做宣传广告、微短剧一集、海报和连环画。</p>
      <label>作品名称</label>
      <input v-model="name" placeholder="例如：湖畔茶广告" />
      <label>想法</label>
      <textarea v-model="idea" rows="6" placeholder="写一两句话或一段描述"></textarea>
      <label>小说原文（可选）</label>
      <textarea v-model="novel" rows="4" placeholder="也可以粘贴小说片段"></textarea>
      <label>时长（秒，可选）</label>
      <input v-model="duration" type="number" min="6" max="180" placeholder="不填则宣传广告默认 18 秒，微短剧默认 60 秒，海报和连环画默认 8 秒" />
      <p class="muted">没填时长时，宣传广告默认 18 秒，微短剧默认 60 秒，海报和连环画默认 8 秒。宣传广告、海报和连环画默认横屏，微短剧默认竖屏。</p>
      <p v-if="error" class="muted">{{ error }}</p>
      <div class="row">
        <button @click="submit" :disabled="!canEnter || busy">{{ busy ? "正在写出策划和稿" : "写出策划和稿" }}</button>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api/client";

type TypeItem = { id: string; name: string; children: string[]; phase1: boolean };

const route = useRoute();
const router = useRouter();
const types = ref<TypeItem[]>([]);
const typeId = ref((route.query.kind as string) || "promo");
const subtype = ref("");
const name = ref("");
const idea = ref("");
const novel = ref("");
const duration = ref("");
const error = ref("");
const busy = ref(false);

const current = computed(() => types.value.find((item) => item.id === typeId.value));
const canEnter = computed(() => {
  if (typeId.value === "promo" || typeId.value === "graphic") return true;
  return typeId.value === "drama" && subtype.value === "微短剧";
});

function onTypeChange() {
  subtype.value = current.value?.children[0] || "";
}

onMounted(async () => {
  const data = await api<{ types: TypeItem[] }>("/api/types");
  types.value = data.types;
  if (!types.value.some((item) => item.id === typeId.value)) typeId.value = "promo";
  subtype.value = current.value?.children.includes("微短剧") && typeId.value === "drama"
    ? "微短剧"
    : current.value?.children[0] || "";
});

async function submit() {
  error.value = "";
  busy.value = true;
  try {
    const created = await api<{ id: string }>("/api/projects", {
      method: "POST",
      body: JSON.stringify({
        name: name.value,
        kind: typeId.value === "drama" ? "drama" : typeId.value === "graphic" ? "graphic" : "promo",
        subtype: subtype.value,
        idea: idea.value,
        novel: novel.value,
        duration: duration.value ? Number(duration.value) : null,
        aspect: typeId.value === "drama" ? "9:16" : "16:9",
        style: typeId.value === "drama" ? "写实剧情" : typeId.value === "graphic" ? "平面构图" : "商业文字动效",
      }),
    });
    await api(`/api/projects/${created.id}/write`, { method: "POST" });
    router.push("/project/" + created.id);
  } catch (err) {
    error.value = err instanceof Error ? err.message : "创建失败";
  } finally {
    busy.value = false;
  }
}
</script>
