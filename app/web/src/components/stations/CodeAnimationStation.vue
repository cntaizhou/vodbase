<template>
  <div>
    <section class="card">
      <h2>代码动画引擎</h2>
      <p class="muted">{{ intro }}</p>
      <div class="banner">
        <strong>统一管线：</strong>{{ pipeline.join(" → ") }}
      </div>
      <p class="muted">只借鉴 animation-skills 的四套开源功能（MIT / Apache-2.0），不硬拷外部源码；排除 remotion 和 gsap-motion。</p>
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
          <div class="muted">{{ engine.license }} · {{ engine.source }} · 接入：{{ engine.works_labels.join("、") }}</div>
        </div>
        <span class="status-pill" :class="engine.recommended ? 'ok' : ''">{{ engine.recommended ? "推荐用于当前类型" : "可独立使用或组合" }}</span>
      </div>
      <p class="muted">{{ engine.uses }}</p>
      <p class="muted">
        预检：<span :class="engine.precheck.ready ? 'ok-text' : 'wait-text'">{{ engine.precheck.ready ? "运行时可用" : "运行时未就绪" }}</span>
        <span v-for="check in engine.precheck.checks" :key="check.name" class="muted"> · {{ check.name }} {{ check.ok ? "✓" : "✗" }}</span>
      </p>
      <p v-if="!engine.precheck.ready" class="muted">{{ engine.hint }}</p>

      <div class="grid" style="grid-template-columns: repeat(auto-fit, minmax(180px, 1fr))">
        <div v-for="(meta, key) in engine.params" :key="key">
          <label>{{ meta.label }}</label>
          <input
            v-if="meta.type === 'number'"
            :value="getVal(engine.id, String(key))"
            type="number"
            @input="setVal(engine.id, String(key), $event, true)"
          />
          <input v-else :value="getVal(engine.id, String(key))" @input="setVal(engine.id, String(key), $event, false)" />
        </div>
      </div>
      <div class="row" style="margin-top: 10px">
        <button class="secondary" type="button" :disabled="busyEngine === engine.id" @click="save(engine)">保存方案</button>
        <button type="button" :disabled="busyEngine === engine.id" @click="run(engine)">跑一遍管线骨架</button>
        <label class="row" style="margin: 0">
          <span class="muted">指定镜头（可不填）</span>
          <input v-model="shotByEngine[engine.id]" placeholder="例如 S01" style="width: 110px" />
        </label>
      </div>
      <p v-if="notes[engine.id]" class="muted">{{ notes[engine.id] }}</p>
      <template v-if="hasResult(engine.id)">
        <p class="muted">
          结果：{{ res(engine.id).status }}。{{ res(engine.id).note }}
          <span v-if="res(engine.id).missing?.length">缺少：{{ res(engine.id).missing?.join("；") }}</span>
        </p>
        <details v-if="res(engine.id).pipeline?.length" style="margin-top: 6px">
          <summary>管线步骤</summary>
          <div v-for="step in res(engine.id).pipeline" :key="step.step" class="muted">
            {{ step.step }} · {{ step.status }} · {{ step.note }}
          </div>
        </details>
      </template>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { api } from "../../api/client";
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
};
type RunResult = { status: string; note: string; missing?: string[]; pipeline?: { step: string; status: string; note: string }[] };

const ws = useWorkspace();
const engines = ref<Engine[]>([]);
const intro = ref("代码动画引擎可独立使用，也可以和编剧、分镜、资产、导出等工序组合。每个引擎统一走草稿抽帧检查 + 无头渲染 + ffmpeg 导出 MP4。");
const pipeline = ref<string[]>(["草稿抽帧检查", "无头渲染", "ffmpeg 导出 MP4"]);
const drafts = reactive<Record<string, Record<string, any>>>({});
const shotByEngine = reactive<Record<string, string>>({});
const notes = reactive<Record<string, string>>({});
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

function getVal(engineId: string, key: string) {
  return drafts[engineId]?.[key] ?? "";
}

function setVal(engineId: string, key: string, event: Event, numeric: boolean) {
  const input = event.target as HTMLInputElement;
  if (!drafts[engineId]) drafts[engineId] = {};
  drafts[engineId][key] = numeric ? Number(input.value) : input.value;
}

async function save(engine: Engine) {
  busyEngine.value = engine.id;
  notes[engine.id] = "";
  try {
    await ws.saveCodeAnim(engine.id, drafts[engine.id], shotByEngine[engine.id] || "");
    notes[engine.id] = "方案已保存到作品的代码动画配置。";
    await ws.load(true);
    await ws.loadWorkspace("code");
  } catch (err) {
    notes[engine.id] = err instanceof Error ? err.message : "方案没有保存";
  } finally {
    busyEngine.value = "";
  }
}

async function run(engine: Engine) {
  busyEngine.value = engine.id;
  notes[engine.id] = "";
  try {
    await ws.saveCodeAnim(engine.id, drafts[engine.id], shotByEngine[engine.id] || "");
    results[engine.id] = (await ws.runCodeAnim(engine.id)) as RunResult;
  } catch (err) {
    notes[engine.id] = err instanceof Error ? err.message : "管线没有运行";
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
