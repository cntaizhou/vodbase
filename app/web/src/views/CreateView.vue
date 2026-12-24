<template>
  <main class="page">
    <section class="card">
      <h1>{{ t("create.title") }}</h1>
      <p>{{ t("create.step") }}</p>
      <label>{{ t("create.kind") }}</label>
      <select v-model="typeId" @change="onTypeChange">
        <option v-for="item in types" :key="item.id" :value="item.id">{{ kindName(item.id, item.name) }}</option>
      </select>
      <p class="muted">{{ t("create.subtypeHint", { list: (current?.children || []).map(childName).join("、") }) }}</p>
      <label>{{ t("create.subtype") }}</label>
      <select v-model="subtype">
        <option v-for="item in current?.children || []" :key="item" :value="item">{{ childName(item) }}</option>
      </select>
      <p v-if="!canEnter" class="muted">{{ t("create.later") }}</p>
      <label>{{ t("create.name") }}</label>
      <input v-model="name" :placeholder="t('create.namePh')" />
      <label>{{ t("create.idea") }}</label>
      <textarea v-model="idea" rows="6" :placeholder="t('create.ideaPh')"></textarea>
      <label>{{ t("create.novel") }}</label>
      <textarea v-model="novel" rows="4" :placeholder="t('create.novelPh')"></textarea>
      <label>{{ t("create.duration") }}</label>
      <input v-model="duration" type="number" min="6" max="180" :placeholder="t('create.durationPh')" />
      <p class="muted">{{ t("create.defaults") }}</p>
      <label>{{ t("create.aspect") }}</label>
      <select v-model="aspect">
        <option v-for="item in aspectOptions" :key="item" :value="item">{{ item }}</option>
      </select>
      <label v-if="typeId === 'social'" class="row">
        <input v-model="keepSingle" type="checkbox" />
        {{ t("create.keepSingle") }}
      </label>
      <div class="row" style="margin-top: 10px">
        <button class="secondary" @click="router.push('/templates')">{{ t("create.fromTemplate") }}</button>
      </div>
      <p v-if="error" class="muted">{{ error }}</p>
      <div class="row">
        <button @click="submit" :disabled="!canEnter || busy">{{ busy ? t("create.submitting") : t("create.submit") }}</button>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api/client";
import { childName, kindName, t } from "../i18n";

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
const aspect = ref("16:9");
const keepSingle = ref(false);
const error = ref("");
const busy = ref(false);

const current = computed(() => types.value.find((item) => item.id === typeId.value));
const canEnter = computed(() => {
  if (typeId.value === "promo" || typeId.value === "graphic" || typeId.value === "social") return true;
  return typeId.value === "drama" && subtype.value === "微短剧";
});
const aspectOptions = computed(() => (typeId.value === "social" ? ["9:16", "16:9", "4:3", "1:1", "3:4"] : ["16:9", "9:16"]));

function defaultAspect(kind: string) {
  return kind === "drama" || kind === "social" ? "9:16" : "16:9";
}

function onTypeChange() {
  subtype.value = current.value?.children[0] || "";
  aspect.value = defaultAspect(typeId.value);
}

onMounted(async () => {
  const data = await api<{ types: TypeItem[] }>("/api/types");
  types.value = data.types;
  if (!types.value.some((item) => item.id === typeId.value)) typeId.value = "promo";
  subtype.value = current.value?.children.includes("微短剧") && typeId.value === "drama"
    ? "微短剧"
    : current.value?.children[0] || "";
  aspect.value = defaultAspect(typeId.value);
});

async function submit() {
  error.value = "";
  busy.value = true;
  try {
    const created = await api<{ id: string }>("/api/projects", {
      method: "POST",
      body: JSON.stringify({
        name: name.value,
        kind: typeId.value === "drama" ? "drama" : typeId.value === "graphic" ? "graphic" : typeId.value === "social" ? "social" : "promo",
        subtype: subtype.value,
        idea: idea.value,
        novel: novel.value,
        duration: duration.value ? Number(duration.value) : null,
        aspect: aspect.value,
        style: typeId.value === "drama" ? "写实剧情" : typeId.value === "graphic" ? "平面构图" : typeId.value === "social" ? "社交短片" : "商业文字动效",
        keep_single_take: keepSingle.value,
      }),
    });
    await api(`/api/projects/${created.id}/write`, { method: "POST" });
    router.push("/project/" + created.id);
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("create.fail");
  } finally {
    busy.value = false;
  }
}
</script>
