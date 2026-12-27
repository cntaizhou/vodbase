<template>
  <div>
    <section class="card">
      <div class="section-head">
        <div>
          <div class="eyebrow">{{ t("overview.nowIn") }}</div>
          <h2 class="ov-step">{{ ws.stepText.value }}</h2>
        </div>
        <span class="status-pill ok">{{ ws.project.value?.status }}</span>
      </div>
      <div class="meta-grid">
        <div class="meta-item">
          <span class="muted">{{ t("overview.system") }}</span>
          <strong>{{ ws.project.value?.status }}</strong>
        </div>
        <div class="meta-item">
          <span class="muted">{{ t("overview.needOnly") }}</span>
          <Tip :text="ws.nextText.value"><span>{{ ws.userNeed.value }}</span></Tip>
        </div>
        <div class="meta-item">
          <span class="muted">{{ t("overview.next") }}</span>
          <strong>{{ ws.nextText.value }}</strong>
        </div>
      </div>
      <p v-if="ws.error.value" class="banner" style="border-left-color: var(--danger)">{{ ws.error.value }}</p>
      <p v-if="ws.payload.value.last_error" class="muted">{{ ws.payload.value.last_error }}</p>
      <p v-if="ws.fallbackNote.value" class="muted">{{ ws.fallbackNote.value }}</p>
      <p v-if="costWarning" class="banner" style="border-left-color: var(--warning, #c08a2e)">{{ costWarning }}</p>
      <ul v-if="ws.riskNotes.value.length" class="muted">
        <li v-for="(note, index) in ws.riskNotes.value" :key="index">{{ note }}</li>
      </ul>
      <div class="actions-bar">
        <t-button theme="primary" variant="base" @click="pickerOpen = true" :disabled="ws.busy.value">{{ t("overview.oneClick") }}</t-button>
        <t-button theme="default" variant="outline" @click="$emit('open', 'capabilities')">{{ t("overview.customCombo") }}</t-button>
        <span class="muted" style="font-size: 12px">{{ t("overview.oneClickHint") }}</span>
      </div>
    </section>

    <div class="wb-columns">
      <section class="card">
        <h2>{{ t("overview.confirmTitle") }}</h2>
        <div class="confirm-grid">
          <div class="confirm-item" :class="{ ok: ws.workspace.value?.confirm.script }">
            <span>{{ confirmLabels.script }}</span>
            <strong>{{ yesNo(ws.workspace.value?.confirm.script) }}</strong>
          </div>
          <div class="confirm-item" :class="{ ok: ws.workspace.value?.confirm.preview }">
            <span>{{ confirmLabels.preview }}</span>
            <strong>{{ yesNo(ws.workspace.value?.confirm.preview) }}</strong>
          </div>
          <div class="confirm-item" :class="{ ok: ws.workspace.value?.confirm.film }">
            <span>{{ confirmLabels.film }}</span>
            <strong>{{ yesNo(ws.workspace.value?.confirm.film) }}</strong>
          </div>
          <div v-if="showCharacterConfirm" class="confirm-item" :class="{ ok: ws.workspace.value?.confirm.head && ws.workspace.value?.confirm.body }">
            <span>{{ t("overview.threeD") }}</span>
            <strong>{{ t("overview.head") }} {{ yesNo(ws.workspace.value?.confirm.head) }} · {{ t("overview.body") }} {{ yesNo(ws.workspace.value?.confirm.body) }}</strong>
          </div>
        </div>
      </section>

      <section class="card">
        <h2>{{ t("overview.quoteTitle") }}</h2>
        <p class="muted">{{ quote?.note || t("overview.loading") }}</p>
        <div v-if="quote" class="quote-box">
          <p>{{ t("overview.targetDur") }}: <NumberFlow :value="Number(quote.duration) || 0" /> {{ t("overview.sec") }}; {{ t("overview.shotsWritten") }}: <NumberFlow :value="Number(quote.shot_count) || 0" /> (<NumberFlow :value="Number(quote.planned_seconds) || 0" :format="{ maximumFractionDigits: 1 }" /> {{ t("overview.sec") }}).</p>
          <p>{{ t("overview.quoteCalls", { calls: "" }) }}<NumberFlow :value="Number(quote.calls) || 0" />{{ t("overview.quoteRest", { yuan: "" }) }}<NumberFlow :value="Number(quote.known_yuan) || 0" :format="{ maximumFractionDigits: 2 }" /> {{ t("overview.unknownCalls") }} <NumberFlow :value="Number(quote.unknown_calls) || 0" /></p>
          <p class="muted">{{ t("overview.stage") }}: {{ quote.stage }}</p>
        </div>
        <div class="actions-bar">
          <t-button theme="default" variant="outline" type="button" :disabled="busyQuote" @click="getCostSheet">{{ t("overview.exportCost") }}</t-button>
          <a v-if="costUrl" :href="costUrl" target="_blank" class="muted">{{ t("overview.viewCost") }}</a>
        </div>
        <p v-if="quoteNote" class="muted">{{ quoteNote }}</p>
      </section>
    </div>

    <ModelPickerDialog
      v-model:visible="pickerOpen"
      :project-id="String(ws.projectId.value || '')"
      :title="t('oc.projectTitle')"
      :confirm-text="t('oc.projectConfirm')"
      @confirm="onModelsPicked"
    />

    <section class="card">
      <h2>{{ t("overview.linesTitle") }}</h2>
      <p class="muted">{{ t("overview.linesHint") }}</p>
      <p v-if="!lines.length" class="empty-note">{{ t("overview.linesEmpty") }}</p>
      <div v-for="line in lines" :key="line.id" class="cue-row">
        <div class="row" style="justify-content: space-between">
          <div>
            <strong>{{ line.label }}</strong>
            <span class="muted"> · {{ line.kind }} · {{ line.status }}<span v-if="line.status === '排队中' && line.queue_position">{{ t("overview.queuePos", { n: line.queue_position }) }}</span></span>
            <span v-if="line.status === '进行中'" class="spinner" style="margin-left: 6px" :aria-label="t('overview.running')"></span>
            <span v-else-if="line.status === '排队中'" class="spinner-dots" style="margin-left: 6px" :aria-label="t('overview.queued')"><span></span><span></span><span></span></span>
            <div class="muted">{{ line.message || line.error || "" }}<span v-if="line.error"> · {{ line.error }}</span></div>
          </div>
          <div class="row">
            <span class="muted"><NumberFlow :value="Number(line.progress) || 0" />%</span>
            <t-button theme="default" variant="outline" size="small" v-if="line.status === '排队中' || line.status === '进行中'" type="button" @click="cancelLine(line.id)">
              {{ t("overview.cancel") }}
            </t-button>
          </div>
        </div>
        <div class="line-bar"><div class="line-bar-fill" :style="{ width: Math.max(2, line.progress) + '%' }"></div></div>
      </div>
    </section>

    <section class="card" v-if="jobInfo">
      <h2>{{ t("overview.jobTitle") }}</h2>
      <p class="muted">{{ t("overview.jobClient") }}: {{ jobInfo.job.client || t("overview.unfilled") }} · {{ t("overview.jobDeadline") }}: {{ jobInfo.job.deadline || t("overview.unfilled") }} · {{ t("models.status") }}: {{ jobInfo.job.delivery_status }}</p>
      <p v-if="jobInfo.revision_rounds" class="muted">{{ t("overview.revisions") }}: {{ jobInfo.revision_rounds }}<span v-if="jobInfo.job.agreed_revisions != null"> / {{ t("overview.agreed") }} {{ jobInfo.job.agreed_revisions }}</span></p>
      <p v-if="jobInfo.revision_warning" class="muted">{{ jobInfo.revision_warning }}</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import ModelPickerDialog from "../ModelPickerDialog.vue";
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import NumberFlow from "@number-flow/vue";
import { api } from "../../api/client";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";
import Tip from "../Tip.vue";

defineEmits<{ open: [station: string] }>();
const ws = useWorkspace();
const costWarning = computed(() => String((ws.workspace.value as any)?.cost_warning || ws.payload.value?.cost_warning || ""));
const confirmLabels = computed(() => {
  if (ws.kind.value === "graphic") {
    return { script: ws.scriptWord.value, preview: "画面预览", film: "成图" };
  }
  if (ws.kind.value === "three") {
    return { script: "资产说明", preview: "3D 预览", film: "成片" };
  }
  return { script: "剧本", preview: "预览", film: "成片" };
});
const showCharacterConfirm = computed(() => ["drama", "anime", "animation", "three"].includes(ws.kind.value));

function yesNo(value: unknown) {
  return value ? t("overview.confirmed") : t("overview.unconfirmed");
}
const lines = computed(() => ws.workspace.value?.lines || []);
let lineTimer: number | undefined;

async function cancelLine(id: string) {
  try {
    await ws.cancelLine(id);
  } catch (err) {
    quoteNote.value = err instanceof Error ? err.message : t("overview.cancelFailed");
  }
}

type Quote = {
  duration: number;
  shot_count: number;
  planned_seconds: number;
  calls: number;
  known_yuan: number;
  unknown_calls: number;
  stage: string;
  note: string;
};
const quote = ref<Quote | null>(null);
const jobInfo = ref<{ job: Record<string, any>; revision_rounds: number; revision_warning: string } | null>(null);
const busyQuote = ref(false);
const costUrl = ref("");
const quoteNote = ref("");

async function loadQuote() {
  if (!ws.projectId.value) return;
  try {
    quote.value = await api<Quote>(`/api/projects/${ws.projectId.value}/quote`);
  } catch {
    quote.value = null;
  }
  try {
    jobInfo.value = await api(`/api/projects/${ws.projectId.value}/job`);
  } catch {
    jobInfo.value = null;
  }
}

async function getCostSheet() {
  busyQuote.value = true;
  quoteNote.value = "";
  try {
    const data = await api<{ url: string }>(`/api/projects/${ws.projectId.value}/cost-sheet`, { method: "POST" });
    costUrl.value = data.url;
    quoteNote.value = t("overview.costExported");
    await loadQuote();
  } catch (err) {
    quoteNote.value = err instanceof Error ? err.message : t("overview.costExportFailed");
  } finally {
    busyQuote.value = false;
  }
}

watch(() => ws.projectId.value, () => void loadQuote());
onMounted(() => {
  void loadQuote();
  void ws.refreshLines();
  lineTimer = window.setInterval(() => {
    const active = lines.value.some((line) => line.status === "排队中" || line.status === "进行中" || line.status === "取消中");
    if (active || lines.value.length) void ws.refreshLines();
  }, 2000);
});
onUnmounted(() => {
  if (lineTimer) window.clearInterval(lineTimer);
});
const pickerOpen = ref(false);

function onModelsPicked() {
  void ws.oneClick();
}
</script>
