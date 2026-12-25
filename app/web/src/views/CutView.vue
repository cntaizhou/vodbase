<template>
  <main class="page narrow">
    <section class="card">
      <div class="banner">
        <div>{{ t("cut.nowIn", { name: audioMode ? t("kind.audio") : t("workbench.cut") }) }}</div>
        <div>{{ t("cut.system") }}</div>
        <div>{{ t("cut.need") }}</div>
        <div>{{ t("cut.next", { next: audioMode ? t("cut.nextAudio") : t("cut.nextVideo") }) }}</div>
      </div>
      <label>{{ t("cut.name") }}</label>
      <t-input v-model="name" :placeholder="t('cut.namePh')" />
      <label>{{ t("cut.file") }}</label>
      <input type="file" accept="video/*" @change="onFile" />
      <p v-if="error" class="muted">{{ error }}</p>
      <t-button theme="primary" variant="base" @click="submit" :disabled="busy || !file">{{ busy ? t("cut.importing") : t("cut.submit") }}</t-button>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api/client";
import { t } from "../i18n";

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
      throw new Error(String(data.detail || t("cut.importFailed")));
    }
    router.push(audioMode.value ? `/project/${created.id}/studio/voice` : `/project/${created.id}/studio/timeline`);
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("cut.importFailed");
  } finally {
    busy.value = false;
  }
}
</script>
