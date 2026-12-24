<template>
  <div>
    <header class="page topbar">
      <div>
        <strong class="brand">{{ t("brand") }}</strong>
        <div class="muted">{{ t("phase") }}</div>
      </div>
      <nav class="row">
        <router-link to="/">{{ t("nav.workbench") }}</router-link>
        <router-link to="/templates">{{ t("nav.templates") }}</router-link>
        <router-link to="/models">{{ t("nav.models") }}</router-link>
        <router-link to="/settings">{{ t("nav.settings") }}</router-link>
        <button class="secondary" @click="toggleLang">{{ isEnglish() ? t("lang.zh") : t("lang.en") }}</button>
      </nav>
    </header>
    <router-view />
  </div>
</template>

<script setup lang="ts">
import { onMounted } from "vue";
import { api } from "./api/client";
import { isEnglish, setLanguage, t } from "./i18n";

async function toggleLang() {
  const next = isEnglish() ? "zh-CN" : "en";
  setLanguage(next);
  await api("/api/settings", { method: "POST", body: JSON.stringify({ language: next }) });
}

onMounted(async () => {
  const data = await api<{ language?: string }>("/api/settings");
  setLanguage(data.language || "zh-CN");
});
</script>
