<template>
  <t-dialog
    :visible="true"
    :header="t('guide.title')"
    :width="720"
    :footer="false"
    dialog-class-name="guide-dialog"
    @close="skip"
  >
    <div class="row" style="justify-content: flex-end; margin-bottom: 2px">
      <t-button variant="outline" size="small" :disabled="busy" @click="skip">{{ t("guide.skip") }}</t-button>
    </div>
    <p class="muted">{{ t("guide.lead") }}</p>

      <div v-if="step === 1">
        <h3>{{ t("guide.step1") }}</h3>
        <p class="muted">{{ t("guide.step1Hint") }}</p>
        <div class="row" style="flex-wrap: wrap">
          <label v-for="item in mainProviders" :key="item.id" class="row" style="margin: 0; width: auto">
            <input type="radio" name="guide-provider" style="width: auto" :checked="providerId === item.id" @change="providerId = item.id" />
            <span>{{ item.name }}<span v-if="item.has_key" class="muted"> · {{ t("guide.hasKey") }}</span></span>
          </label>
        </div>
        <label style="margin-top: 10px">{{ t("guide.keyLabel", { name: providerName(providerId) }) }}</label>
        <div class="row">
          <t-input v-model="key" type="password" :placeholder="t('models.keyPh')" style="max-width: 360px" autocomplete="off" />
          <t-button theme="primary" variant="base" type="button" :disabled="busy || !key.trim()" @click="saveKey">{{ t("guide.saveKeyNext") }}</t-button>
        </div>
        <p v-if="error" class="muted">{{ error }}</p>
        <p class="muted">{{ t("guide.keyNote") }}</p>
      </div>

      <div v-if="step === 2">
        <h3>{{ t("guide.step2") }}</h3>
        <p class="muted">{{ t("guide.step2Hint") }}</p>
        <p v-if="!textModels.length" class="muted">{{ t("guide.noTextModel") }}</p>
        <div v-for="item in textModels" :key="item.id" class="cue-row">
          <label class="row" style="margin: 0; width: auto">
            <input type="radio" name="guide-model" style="width: auto" :checked="modelId === item.id" @change="modelId = item.id" />
            <span>
              <strong>{{ item.name }}</strong>
              <span class="muted"> · {{ providerName(item.provider) }} · {{ item.id }}</span>
              <span class="muted"> · {{ (item.tiers || []).join(" / ") }}</span>
            </span>
          </label>
        </div>
        <label style="margin-top: 10px">{{ t("guide.tierLabel") }}</label>
        <div class="row" style="flex-wrap: wrap">
          <label class="row" style="margin: 0; width: auto">
            <input type="radio" name="guide-tier" style="width: auto" :checked="tierChoice === 'preview'" @change="tierChoice = 'preview'" />
            <span>{{ t("guide.tierPreview") }}</span>
          </label>
          <label class="row" style="margin: 0; width: auto">
            <input type="radio" name="guide-tier" style="width: auto" :checked="tierChoice === 'final'" @change="tierChoice = 'final'" />
            <span>{{ t("guide.tierFinal") }}</span>
          </label>
          <label class="row" style="margin: 0; width: auto">
            <input type="radio" name="guide-tier" style="width: auto" :checked="tierChoice === 'both'" @change="tierChoice = 'both'" />
            <span>{{ t("guide.tierBoth") }}</span>
          </label>
        </div>
        <p class="muted">{{ t("guide.tierHint") }}</p>
        <p v-if="error" class="muted">{{ error }}</p>
        <div class="row" style="margin-top: 10px">
          <t-button theme="default" variant="outline" type="button" :disabled="busy" @click="step = 1">{{ t("guide.back") }}</t-button>
          <t-button theme="primary" variant="base" type="button" :disabled="busy || !modelId" @click="saveModel">{{ t("guide.saveModelNext") }}</t-button>
        </div>
      </div>

      <div v-if="step === 3">
        <h3>{{ t("guide.step3") }}</h3>
        <p class="muted">{{ t("guide.doneText", { name: modelName }) }}</p>
        <p class="muted">{{ t("guide.optionalNote") }}</p>
        <div class="row" style="margin-top: 10px">
          <t-button theme="primary" type="button" @click="finish">{{ t("guide.backHome") }}</t-button>
          <router-link class="btn secondary" to="/models" @click="finish()">{{ t("guide.openModels") }}</router-link>
        </div>
      </div>
  </t-dialog>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api } from "../api/client";
import { t } from "../i18n";

type Provider = { id: string; name: string; has_key: boolean; enabled: boolean; deleted?: boolean };
type Model = { id: string; name: string; provider: string; capabilities: string[]; tiers: string[]; enabled: boolean };

const emit = defineEmits<{ done: [] }>();
const providers = ref<Provider[]>([]);
const models = ref<Model[]>([]);
const step = ref(1);
const providerId = ref("volcengine");
const key = ref("");
const modelId = ref("");
const tierChoice = ref<"preview" | "final" | "both">("both");
const busy = ref(false);
const error = ref("");

const mainProviders = computed(() => {
  const order = ["volcengine", "deepseek", "unicom"];
  return providers.value.filter((item) => !item.deleted && order.includes(item.id)).sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id));
});
const providerModels = computed(() => models.value.filter((item) => item.provider === providerId.value && item.enabled !== false));
const textModels = computed(() => {
  const own = providerModels.value.filter((item) => (item.capabilities || []).some((cap) => cap === "文本推理" || cap === "深度思考"));
  if (own.length) return own;
  return models.value.filter((item) => item.enabled !== false && (item.capabilities || []).includes("文本推理"));
});
const modelName = computed(() => models.value.find((item) => item.id === modelId.value)?.name || modelId.value);

function providerName(id: string) {
  return providers.value.find((item) => item.id === id)?.name || id;
}

async function refresh() {
  const data = await api<{ providers: Provider[]; models: Model[] }>("/api/models");
  providers.value = data.providers || [];
  models.value = data.models || [];
}

async function saveKey() {
  if (!key.value.trim()) return;
  busy.value = true;
  error.value = "";
  try {
    await api(`/api/models/providers/${encodeURIComponent(providerId.value)}/keys`, {
      method: "POST",
      body: JSON.stringify({ provider: providerId.value, key: key.value }),
    });
    key.value = "";
    await refresh();
    const first = textModels.value[0];
    modelId.value = first ? first.id : "";
    tierChoice.value = "both";
    step.value = 2;
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("guide.saveFailed");
  } finally {
    busy.value = false;
  }
}

async function saveModel() {
  if (!modelId.value) return;
  busy.value = true;
  error.value = "";
  try {
    const tiers = tierChoice.value === "both" ? ["试看档", "成片档"] : tierChoice.value === "preview" ? ["试看档"] : ["成片档"];
    await api(`/api/models/${encodeURIComponent(modelId.value)}`, {
      method: "POST",
      body: JSON.stringify({ enabled: true, tiers }),
    });
    await api("/api/settings", {
      method: "POST",
      body: JSON.stringify({
        preferred_text_models: {
          preview: tierChoice.value === "final" ? "" : modelId.value,
          final: tierChoice.value === "preview" ? "" : modelId.value,
        },
        onboarding_done: true,
      }),
    });
    step.value = 3;
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("guide.saveFailed");
  } finally {
    busy.value = false;
  }
}

async function markDone() {
  try {
    await api("/api/settings", { method: "POST", body: JSON.stringify({ onboarding_done: true }) });
  } catch {
    /* 记录跳过失败不挡用户 */
  }
}

async function skip() {
  await markDone();
  emit("done");
}

function finish() {
  emit("done");
}

onMounted(async () => {
  try {
    await refresh();
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("error.requestFailed");
  }
});
</script>

<style scoped>
.guide-overlay {
  position: fixed;
  inset: 0;
  background: rgba(20, 30, 24, 0.5);
  backdrop-filter: blur(6px);
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 7vh 16px;
  overflow: auto;
  z-index: 60;
}
.guide-card {
  width: min(720px, 100%);
  padding: 24px 26px;
  box-shadow: var(--shadow-lg);
  animation: guide-in 0.3s ease both;
}
@keyframes guide-in {
  from { opacity: 0; transform: translateY(10px) scale(0.99); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}
</style>
