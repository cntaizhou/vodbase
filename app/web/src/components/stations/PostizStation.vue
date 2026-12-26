<template>
  <div>
    <section class="card">
      <div class="row" style="justify-content: space-between; flex-wrap: wrap">
        <h2 style="margin: 0">{{ t("postiz.stationTitle") }}</h2>
        <div class="row">
          <t-button theme="default" variant="outline" type="button" :disabled="loading" @click="load">{{ t("common.refresh") }}</t-button>
          <a class="btn secondary" :href="consoleUrl" target="_blank" rel="noreferrer">{{ t("postiz.openConsole") }} ↗</a>
          <router-link class="btn secondary" to="/settings">{{ t("postiz.openSettings") }}</router-link>
        </div>
      </div>
      <p class="muted">{{ t("postiz.stationHint") }}</p>
      <div class="banner">
        <div>
          {{ t("postiz.serviceLine", {
            installed: status?.installed ? t("postiz.yes") : t("postiz.no"),
            running: status?.running ? t("postiz.yes") : t("postiz.no"),
            reachable: status?.reachable ? t("postiz.yes") : t("postiz.no"),
            url: status?.url || config?.base_url || "http://127.0.0.1:4007",
          }) }}
        </div>
        <div class="muted">
          {{ t("postiz.keyLine", { mask: config?.api_key_masked || t("postiz.noKey") }) }} · {{ t("postiz.licenseLine", { license: status?.license || "AGPL-3.0" }) }}
        </div>
      </div>
      <p v-if="error" class="muted">{{ error }}</p>
    </section>

    <section class="card">
      <h2>{{ t("postiz.gateTitle") }}</h2>
      <p v-if="eligibility?.eligible" class="muted">{{ t("postiz.gateOk") }}</p>
      <div v-else>
        <p class="muted">{{ t("postiz.gateNo") }}</p>
        <ul class="muted">
          <li v-for="(reason, index) in eligibility?.reasons || []" :key="'rs-' + index">{{ translateError(reason) }}</li>
        </ul>
      </div>
      <p class="muted">{{ t("postiz.gateNote") }}</p>
    </section>

    <section class="card" v-if="eligibility?.eligible">
      <h2>{{ t("postiz.composeTitle") }}</h2>
      <p v-if="channelError" class="muted">{{ translateError(channelError) }}</p>
      <p v-if="!channels.length && !channelError" class="muted">{{ t("postiz.noChannel") }}</p>
      <div v-if="channels.length">
        <label>{{ t("postiz.channel") }}</label>
        <t-select :placeholder="t('postiz.pickChannel')"  v-model="integrationId">
          <t-option value="">{{ t("postiz.pickChannel") }}</t-option>
          <t-option v-for="item in channels" :key="item.id" :value="item.id">
            {{ item.name }} · {{ item.identifier }}<span v-if="item.disabled"> ({{ t("postiz.disabled") }})</span>
          </t-option>
        </t-select>
        <label style="margin-top: 10px">{{ t("postiz.media") }}</label>
        <t-select :placeholder="t('postiz.mediaNone')"  v-model="media">
          <t-option value="">{{ t("postiz.mediaNone") }}</t-option>
          <t-option v-for="item in mediaItems" :key="item.path" :value="item.path">
            {{ item.label }} · {{ item.name }}
          </t-option>
        </t-select>
        <p v-if="!mediaItems.length" class="muted">{{ t("postiz.mediaEmpty") }}</p>
        <label style="margin-top: 10px">{{ t("postiz.content") }}</label>
        <t-textarea v-model="content" :autosize="{ minRows: 5 }" :placeholder="t('postiz.contentPh')" />
        <label style="margin-top: 10px">{{ t("postiz.action") }}</label>
        <div class="row" style="flex-wrap: wrap">
          <label class="row" style="margin: 0; width: auto"><input type="radio" name="pz-action" style="width: auto" value="draft" v-model="action" /> {{ t("postiz.actionDraft") }}</label>
          <label class="row" style="margin: 0; width: auto"><input type="radio" name="pz-action" style="width: auto" value="now" v-model="action" /> {{ t("postiz.actionNow") }}</label>
          <label class="row" style="margin: 0; width: auto"><input type="radio" name="pz-action" style="width: auto" value="schedule" v-model="action" /> {{ t("postiz.actionSchedule") }}</label>
        </div>
        <div v-if="action === 'schedule'" class="row" style="margin-top: 8px">
          <label style="margin: 0">{{ t("postiz.scheduleAt") }}</label>
          <input v-model="scheduleAt" type="datetime-local" style="max-width: 260px" />
        </div>
        <div class="row" style="margin-top: 10px">
          <t-button theme="primary" variant="base" type="button" :disabled="busy || !integrationId || (!content.trim() && !media) || (action === 'schedule' && !scheduleAt)" @click="submit">
            {{ busy ? t("common.loading") : t("postiz.submit") }}
          </t-button>
        </div>
        <p v-if="note" class="muted">{{ note }}</p>
      </div>
    </section>

    <section class="card">
      <h2>{{ t("postiz.historyTitle") }}</h2>
      <p v-if="!history.length" class="muted">{{ t("postiz.historyEmpty") }}</p>
      <div v-for="(item, index) in history" :key="'pz-' + index" class="cue-row">
        <div class="row" style="justify-content: space-between">
          <strong>{{ item.integration_name }} · {{ actionLabel(item.action) }}</strong>
          <span class="muted">{{ item.at }}</span>
        </div>
        <div class="muted">{{ item.content }}</div>
        <div v-if="item.media" class="muted">{{ t("postiz.media") }}: {{ item.media }}</div>
        <div class="muted">{{ t("postiz.dateLine") }}: {{ item.date }}<span v-if="item.post_id"> · id {{ item.post_id }}</span></div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { api } from "../../api/client";
import { t, translateError } from "../../i18n";
import { confirmDialog } from "../../ui";
import { useWorkspace } from "../../workspace/context";

type PublishData = {
  eligibility: { eligible: boolean; reasons: string[] };
  media: { label: string; name: string; path: string }[];
  channels: { id: string; name: string; identifier: string; disabled: boolean }[];
  channel_error: string;
  postiz: {
    status: { installed: boolean; running: boolean; reachable: boolean; url: string; license: string } | null;
    config: { base_url: string; api_key_masked: string; has_key: boolean } | null;
  };
  history: { at: string; action: string; integration_name: string; content: string; media: string; date: string; post_id?: string }[];
};

const ws = useWorkspace();
const loading = ref(false);
const busy = ref(false);
const error = ref("");
const note = ref("");
const data = ref<PublishData | null>(null);
const integrationId = ref("");
const media = ref("");
const content = ref("");
const action = ref<"draft" | "now" | "schedule">("draft");
const scheduleAt = ref("");

const status = computed(() => data.value?.postiz?.status || null);
const config = computed(() => data.value?.postiz?.config || null);
const consoleUrl = computed(() => status.value?.url || config.value?.base_url || "http://127.0.0.1:4007");
const eligibility = computed(() => data.value?.eligibility || null);
const channels = computed(() => data.value?.channels || []);
const mediaItems = computed(() => data.value?.media || []);
const history = computed(() => data.value?.history || []);
const channelError = computed(() => data.value?.channel_error || "");

function actionLabel(value: string) {
  if (value === "now") return t("postiz.actionNow");
  if (value === "schedule") return t("postiz.actionSchedule");
  return t("postiz.actionDraft");
}

async function load() {
  if (!ws.projectId.value) return;
  loading.value = true;
  error.value = "";
  try {
    data.value = await api<PublishData>(`/api/projects/${ws.projectId.value}/publish`);
    if (!integrationId.value && channels.value.length) integrationId.value = channels.value[0].id;
    if (!media.value && mediaItems.value.length) media.value = mediaItems.value[0].path;
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    loading.value = false;
  }
}

async function submit() {
  if (!ws.projectId.value) return;
  const label = actionLabel(action.value);
  const ask = action.value === "schedule"
    ? t("postiz.confirmSchedule", { name: channels.value.find((c) => c.id === integrationId.value)?.name || "", time: scheduleAt.value })
    : action.value === "now"
      ? t("postiz.confirmNow", { name: channels.value.find((c) => c.id === integrationId.value)?.name || "" })
      : t("postiz.confirmDraft");
  if (!(await confirmDialog({ body: ask, danger: action.value === "now" }))) return;
  busy.value = true;
  note.value = "";
  error.value = "";
  try {
    const result = await api<{ ok: boolean; history: PublishData["history"] }>(`/api/projects/${ws.projectId.value}/publish`, {
      method: "POST",
      body: JSON.stringify({
        action: action.value,
        integration_id: integrationId.value,
        content: content.value,
        media: media.value,
        schedule_at: scheduleAt.value,
      }),
    });
    note.value = t("postiz.submitted", { action: label });
    content.value = "";
    if (result.history && data.value) data.value = { ...data.value, history: result.history };
    await load();
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("postiz.submitFailed");
  } finally {
    busy.value = false;
  }
}

watch(
  () => ws.projectId.value,
  () => void load(),
);
onMounted(load);
</script>
