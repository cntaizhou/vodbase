<template>
  <div>
    <section class="card">
      <h2>{{ t("codeAnim.title") }}</h2>
      <p class="muted">{{ intro }}</p>
      <div class="banner">
        <strong>{{ t("codeAnim.pipeline") }}:</strong> {{ pipeline.join(" → ") }}
      </div>
      <p class="muted">{{ t("codeAnim.licenseNote") }}</p>
    </section>

    <section
      v-for="engine in engines"
      :key="engine.id"
      class="card"
      :class="{ 'card-picked': currentEngine === engine.id }"
    >
      <div class="row" style="justify-content: space-between">
        <div>
          <h3 style="margin: 0">{{ engine.name }}</h3>
          <div class="muted">{{ engine.license }} · {{ engine.source }} · {{ t("codeAnim.works") }}: {{ engine.works_labels.join("、") }}</div>
        </div>
        <span class="status-pill" :class="engine.recommended ? 'ok' : ''">{{ engine.recommended ? t("codeAnim.recommended") : t("codeAnim.combinable") }}</span>
      </div>
      <p class="muted">{{ engine.uses }}</p>
      <p class="muted">
        {{ t("codeAnim.precheck") }}: <span :class="engine.precheck.ready ? 'ok-text' : 'wait-text'">{{ engine.precheck.ready ? t("codeAnim.ready") : t("codeAnim.notReady") }}</span>
        <span v-for="check in engine.precheck.checks" :key="check.name" class="muted"> · {{ check.name }} {{ check.ok ? "✓" : "✗" }}</span>
      </p>
      <p v-if="!engine.precheck.ready" class="muted">{{ engine.hint }}</p>

      <div class="grid" style="grid-template-columns: repeat(auto-fit, minmax(180px, 1fr))">
        <div v-for="(meta, key) in engine.params" :key="key">
          <label>{{ meta.label }}</label>
          <t-input-number
            v-if="meta.type === 'number'"
            :value="Number(getVal(engine.id, String(key))) || 0"
            theme="normal"
            style="width: 100%"
            @change="setVal(engine.id, String(key), { value: $event }, true)"
          />
          <t-input v-else :value="String(getVal(engine.id, String(key)))" @change="setVal(engine.id, String(key), { value: $event }, false)" />
        </div>
      </div>
      <div class="row" style="margin-top: 10px">
        <t-button theme="default" variant="outline" type="button" :disabled="busyEngine === engine.id" @click="save(engine)">{{ t("codeAnim.saveSpec") }}</t-button>
        <t-button theme="primary" variant="base" type="button" :disabled="busyEngine === engine.id" @click="run(engine, 'draft')">{{ t("codeAnim.runSkeleton") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="busyEngine === engine.id" @click="run(engine, 'final')">{{ t("codeAnim.runFinal") }}</t-button>
        <label class="row" style="margin: 0">
          <span class="muted">{{ t("codeAnim.shotOptional") }}</span>
          <t-input v-model="shotByEngine[engine.id]" :placeholder="t('codeAnim.shotPh')" style="width: 110px" />
        </label>
      </div>
      <p v-if="notes[engine.id]" class="muted">{{ notes[engine.id] }}</p>
      <template v-if="hasResult(engine.id)">
        <p class="muted">
          {{ t("codeAnim.result") }}: {{ res(engine.id).status }}. {{ res(engine.id).note }}
          <span v-if="res(engine.id).missing?.length">{{ t("codeAnim.missing") }}: {{ res(engine.id).missing?.join("；") }}</span>
        </p>
        <details v-if="res(engine.id).pipeline?.length" style="margin-top: 6px">
          <summary>{{ t("codeAnim.steps") }}</summary>
          <div v-for="step in res(engine.id).pipeline" :key="step.step" class="muted">
            {{ step.step }} · {{ step.status }} · {{ step.note }}
          </div>
        </details>
      </template>
      <template v-else-if="engine.output?.file">
        <p class="muted">{{ t("codeAnim.result") }}: {{ engine.output.note }}</p>
      </template>
      <div v-if="videoUrl(engine)" style="margin-top: 10px">
        <div class="muted">{{ t("codeAnim.videoPreview") }}</div>
        <video :src="videoUrl(engine)" controls preload="metadata" style="max-width: 460px; width: 100%; border-radius: 12px; background: #111"></video>
        <div class="row" style="margin-top: 8px; align-items: center">
          <t-button theme="default" variant="outline" type="button" :disabled="busyEngine === engine.id || ws.busy.value" @click="attach(engine)">{{ engine.film_attached ? t("codeAnim.filmRemove") : t("codeAnim.filmAttach") }}</t-button>
          <span class="status-pill" :class="engine.film_attached ? 'ok' : ''">{{ engine.film_attached ? t("codeAnim.filmAttached") : t("codeAnim.filmNotAttached") }}</span>
          <span v-if="attachNotes[engine.id]" class="muted">{{ attachNotes[engine.id] }}</span>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { api } from "../../api/client";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

type ParamMeta = { label: string; type: string; default: string | number };
type Check = { name: string; ok: boolean; detail: string };
type Engine = {
  id: string;
  name: string;
  license: string;
  source: string;
  uses: string;
  hint: string;
  works_labels: string[];
  recommended: boolean;
  params: Record<string, ParamMeta>;
  precheck: { ready: boolean; checks: Check[]; hint: string };
  saved?: Record<string, any>;
  output?: { file?: string; mode?: string; seconds?: number; note?: string; engine_impl?: string };
  film_attached?: boolean;
};
type RunResult = { status: string; note: string; missing?: string[]; file?: string; seconds?: number; pipeline?: { step: string; status: string; note: string }[]; output?: { file?: string; note?: string } };

const ws = useWorkspace();
const engines = ref<Engine[]>([]);
const intro = ref(t("codeAnim.intro"));
const pipeline = ref<string[]>([t("codeAnim.frameCheck"), t("codeAnim.headless"), t("codeAnim.ffmpegExport")]);
const drafts = reactive<Record<string, Record<string, any>>>({});
const shotByEngine = reactive<Record<string, string>>({});
const notes = reactive<Record<string, string>>({});
const attachNotes = reactive<Record<string, string>>({});
const results = reactive<Record<string, RunResult>>({});
const busyEngine = ref("");
const currentEngine = computed(() => String(ws.payload.value.code_animation ? Object.keys(ws.payload.value.code_animation)[0] || "" : ""));

async function load() {
  const data = await api<{ project_kind: string; engines: Engine[]; shared_pipeline: string[]; note: string }>(
    `/api/projects/${ws.projectId.value}/code-animation`,
  );
  engines.value = data.engines || [];
  pipeline.value = data.shared_pipeline || pipeline.value;
  intro.value = data.note || intro.value;
  for (const engine of engines.value) {
    if (!drafts[engine.id]) drafts[engine.id] = {};
    for (const [key, meta] of Object.entries(engine.params)) {
      if (drafts[engine.id][key] === undefined) drafts[engine.id][key] = meta.default;
    }
    if (!shotByEngine[engine.id]) shotByEngine[engine.id] = String(engine.saved?.shot_id || "");
  }
}

function hasResult(engineId: string) {
  return Boolean(results[engineId]);
}

function res(engineId: string): RunResult {
  return results[engineId] || { status: "", note: "" };
}

function videoUrl(engine: Engine) {
  const list = engines.value.find((item) => item.id === engine.id);
  const rel = res(engine.id).file || res(engine.id).output?.file || list?.output?.file || engine.output?.file || "";
  if (!rel) return "";
  const project = ws.project.value as (Record<string, any> | null);
  const account = String(project?.account || "local");
  const pid = String(project?.id || ws.projectId.value);
  const stamp = String(project?.updated_at || "").replace(/[ :]/g, "");
  return `/media/projects/${account}/${pid}/${rel}?t=${stamp}`;
}

function getVal(engineId: string, key: string) {
  return drafts[engineId]?.[key] ?? "";
}

function setVal(engineId: string, key: string, event: Event | { value?: unknown } | unknown, numeric: boolean) {
  if (!drafts[engineId]) drafts[engineId] = {};
  let value: unknown = event;
  if (value && typeof value === "object" && "target" in (value as Record<string, unknown>)) {
    value = (value as { target?: { value?: unknown } }).target?.value;
  } else if (value && typeof value === "object" && "value" in (value as Record<string, unknown>)) {
    value = (value as { value?: unknown }).value;
  }
  drafts[engineId][key] = numeric ? Number(value ?? 0) : String(value ?? "");
}

async function save(engine: Engine) {
  busyEngine.value = engine.id;
  notes[engine.id] = "";
  try {
    await ws.saveCodeAnim(engine.id, drafts[engine.id], shotByEngine[engine.id] || "");
    notes[engine.id] = t("codeAnim.saved");
    await ws.load(true);
    await ws.loadWorkspace("code");
  } catch (err) {
    notes[engine.id] = err instanceof Error ? err.message : t("codeAnim.saveFailed");
  } finally {
    busyEngine.value = "";
  }
}

async function attach(engine: Engine) {
  busyEngine.value = engine.id;
  attachNotes[engine.id] = "";
  try {
    const res = (await ws.attachCodeAnim(engine.id, !engine.film_attached)) as { note?: string };
    const fresh = await api<any>(`/api/projects/${ws.projectId.value}/code-animation`);
    engines.value = fresh.engines || engines.value;
    attachNotes[engine.id] = res.note || "";
  } catch (err) {
    attachNotes[engine.id] = err instanceof Error ? err.message : t("error.requestFailed");
  } finally {
    busyEngine.value = "";
  }
}

async function run(engine: Engine, mode: "draft" | "final" = "draft") {
  busyEngine.value = engine.id;
  notes[engine.id] = mode === "final" ? t("codeAnim.runningFinal") : t("codeAnim.running");
  try {
    await ws.saveCodeAnim(engine.id, drafts[engine.id], shotByEngine[engine.id] || "");
    results[engine.id] = (await ws.runCodeAnim(engine.id, mode)) as RunResult;
    const fresh = await api<any>(`/api/projects/${ws.projectId.value}/code-animation`);
    engines.value = fresh.engines || engines.value;
    notes[engine.id] = "";
    await ws.load(true);
  } catch (err) {
    notes[engine.id] = err instanceof Error ? err.message : t("codeAnim.runFailed");
  } finally {
    busyEngine.value = "";
  }
}

onMounted(() => {
  void load();
});
watch(
  () => ws.projectId.value,
  () => {
    void load();
  },
);
</script>
