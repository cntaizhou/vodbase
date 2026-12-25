<template>
  <main class="login-page">
    <section class="card login-card">
      <div class="brand-wrap" style="margin-bottom: 14px">
        <span class="brand-seal">千</span>
        <span class="brand-text">
          <strong class="brand">{{ t("brand") }}</strong>
          <span class="brand-sub">{{ t("phase") }}</span>
        </span>
      </div>
      <h1>{{ setup ? t("auth.setupTitle") : t("auth.loginTitle") }}</h1>
      <p class="muted">{{ setup ? t("auth.setupHint") : t("auth.loginHint") }}</p>

      <label>{{ t("auth.username") }}</label>
      <t-input v-model="username" :placeholder="t('auth.usernamePh')" autocomplete="username" />

      <label>{{ t("auth.password") }}</label>
      <t-input v-model="password" type="password" :placeholder="t('auth.passwordPh')" autocomplete="current-password" @enter="submit" />

      <template v-if="setup">
        <label>{{ t("auth.confirm") }}</label>
        <t-input v-model="confirm" type="password" :placeholder="t('auth.confirmPh')" @enter="submit" />
      </template>

      <p v-if="error" class="login-error">{{ error }}</p>

      <div class="actions-bar">
        <t-button theme="primary" :loading="busy" :disabled="busy || !username.trim() || password.length < 4" @click="submit">
          {{ setup ? t("auth.setupBtn") : t("auth.loginBtn") }}
        </t-button>
      </div>
      <p class="muted" style="font-size: 12px; margin-top: 14px">{{ t("auth.localNote") }}</p>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { t } from "../i18n";

const route = useRoute();
const router = useRouter();
const setup = ref(false);
const username = ref("");
const password = ref("");
const confirm = ref("");
const error = ref("");
const busy = ref(false);

async function loadMe() {
  try {
    const res = await fetch("/api/auth/me");
    const data = await res.json();
    if (data.authenticated) {
      router.replace("/");
      return;
    }
    setup.value = !data.setup;
  } catch {
    setup.value = false;
  }
}

async function submit() {
  error.value = "";
  const name = username.value.trim();
  if (!name || password.value.length < 4) {
    error.value = t("auth.needInput");
    return;
  }
  if (setup.value && password.value !== confirm.value) {
    error.value = t("auth.mismatch");
    return;
  }
  busy.value = true;
  try {
    const path = setup.value ? "/api/auth/setup" : "/api/auth/login";
    const body = setup.value
      ? { username: name, password: password.value }
      : { username: name, password: password.value };
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(String(data.detail || t("auth.failed")));
    }
    const next = typeof route.query.next === "string" && route.query.next.startsWith("/") ? route.query.next : "/";
    window.location.assign(next);
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("auth.failed");
  } finally {
    busy.value = false;
  }
}

onMounted(loadMe);
</script>
