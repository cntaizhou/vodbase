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

      <template v-if="!setup && ssoAvailable">
        <div class="sso-block">
          <t-button theme="primary" variant="base" block :href="ssoHref">{{ t("auth.ssoBtn") }}</t-button>
          <p class="muted" style="font-size: 12px; margin-top: 6px">{{ t("auth.ssoHint") }}</p>
        </div>
        <div class="sso-divider"><span>{{ t("auth.ssoOr") }}</span></div>
      </template>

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
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { t } from "../i18n";

const route = useRoute();
const router = useRouter();
const setup = ref(false);
const ssoAvailable = ref(false);
const username = ref("");
const password = ref("");
const confirm = ref("");
const error = ref("");
const busy = ref(false);
const ssoHref = computed(() => {
  const next = typeof route.query.next === "string" && route.query.next.startsWith("/") ? route.query.next : "/";
  return `/api/auth/casdoor/login?next=${encodeURIComponent(next)}`;
});

async function loadMe() {
  try {
    const res = await fetch("/api/auth/me");
    const data = await res.json();
    if (data.authenticated) {
      router.replace("/");
      return;
    }
    setup.value = !data.setup;
    ssoAvailable.value = Boolean(data.casdoor_sso);
    const ssoError = typeof route.query.casdoor_error === "string" ? route.query.casdoor_error : "";
    if (ssoError) error.value = ssoError;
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

<style scoped>
.sso-block { margin: 10px 0 4px; }
.sso-divider { display: flex; align-items: center; gap: 10px; margin: 14px 0 10px; color: #8a8578; font-size: 12px; }
.sso-divider::before, .sso-divider::after { content: ""; flex: 1; height: 1px; background: #dcd6c8; }
</style>
