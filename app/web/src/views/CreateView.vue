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
      <p v-if="!canEnter" class="muted">
        {{ typeId === "three" && subtype !== "3D 角色" ? "立体内容先接通 3D 角色；场景和产品展示后面再做。" : t("create.later") }}
      </p>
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
      <label>{{ t("create.director") }}</label>
      <select v-model="directorPreset">
        <option value="">{{ t("create.directorNone") }}</option>
        <option v-for="item in directors" :key="item.id" :value="item.id">{{ item.nameZh }}</option>
      </select>
      <p class="muted">{{ t("create.directorHint") }}</p>
      <label>{{ t("create.borrow") }}</label>
      <select v-model="directorBorrow">
        <option value="">{{ t("create.directorNone") }}</option>
        <option v-for="item in directors" :key="'b-' + item.id" :value="item.id">{{ item.nameZh }}</option>
      </select>
      <label>{{ t("create.borrowDim") }}</label>
      <select v-model="borrowDim">
        <option value="">{{ t("create.directorNone") }}</option>
        <option v-for="item in dims" :key="item" :value="item">{{ item }}</option>
      </select>
      <label>{{ t("create.light") }}</label>
      <select v-model="lightPreset">
        <option value="">{{ t("create.baseline") }}</option>
        <option v-for="item in lights" :key="item.id" :value="item.id">{{ item.nameZh }}</option>
      </select>
      <label>{{ t("create.aesthetic") }}</label>
      <select v-model="aestheticPreset">
        <option value="">{{ t("create.baseline") }}</option>
        <option v-for="item in aesthetics" :key="item.id" :value="item.id">{{ item.nameZh }}</option>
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
const directorPreset = ref("");
const directorBorrow = ref("");
const borrowDim = ref("");
const lightPreset = ref("");
const aestheticPreset = ref("");
const directors = ref<{ id: string; nameZh: string }[]>([]);
const lights = ref<{ id: string; nameZh: string }[]>([]);
const aesthetics = ref<{ id: string; nameZh: string }[]>([]);
const dims = ref<string[]>([]);
const error = ref("");
const busy = ref(false);

const current = computed(() => types.value.find((item) => item.id === typeId.value));
const canEnter = computed(() => {
  if (typeId.value === "promo" || typeId.value === "graphic" || typeId.value === "social" || typeId.value === "anime") return true;
  if (typeId.value === "drama") return true;
  if (typeId.value === "three") return subtype.value === "3D 角色";
  return false;
});
const aspectOptions = computed(() => (typeId.value === "social" ? ["9:16", "16:9", "4:3", "1:1", "3:4"] : ["16:9", "9:16"]));
const styleByKind: Record<string, string> = {
  drama: "写实剧情",
  graphic: "平面构图",
  social: "社交短片",
  anime: "动画动漫",
  three: "立体展示",
  promo: "商业文字动效",
};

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
  const presets = await api<{
    directors: { id: string; nameZh: string }[];
    lights: { id: string; nameZh: string }[];
    aesthetics: { id: string; nameZh: string }[];
    dims: string[];
  }>("/api/presets");
  directors.value = presets.directors || [];
  lights.value = presets.lights || [];
  aesthetics.value = presets.aesthetics || [];
  dims.value = presets.dims || [];
});

async function submit() {
  error.value = "";
  busy.value = true;
  try {
    const created = await api<{ id: string }>("/api/projects", {
      method: "POST",
      body: JSON.stringify({
        name: name.value,
        kind: typeId.value,
        subtype: subtype.value,
        idea: idea.value,
        novel: novel.value,
        duration: duration.value ? Number(duration.value) : null,
        aspect: aspect.value,
        style: styleByKind[typeId.value] || "商业文字动效",
        keep_single_take: keepSingle.value,
        director_preset: directorPreset.value,
        director_borrow: directorBorrow.value,
        director_borrow_dims: borrowDim.value ? [borrowDim.value] : [],
        light_preset: lightPreset.value,
        aesthetic_preset: aestheticPreset.value,
      }),
    });
    await api(`/api/projects/${created.id}/write`, { method: "POST" });
    const mode = String(route.query.mode || "");
    const flowId = String(route.query.flow || "");
    if (mode === "oneclick") {
      await api(`/api/projects/${created.id}/one-click`, { method: "POST" });
      router.push(`/project/${created.id}/studio/home`);
      return;
    }
    if (mode === "custom") {
      await api(`/api/projects/${created.id}/custom-combo`, {
        method: "POST",
        body: JSON.stringify({ mode: "custom", enabled: [], flow_id: flowId }),
      });
      router.push(`/project/${created.id}/studio/capabilities`);
      return;
    }
    router.push(`/project/${created.id}/studio/home`);
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("create.fail");
  } finally {
    busy.value = false;
  }
}
</script>
