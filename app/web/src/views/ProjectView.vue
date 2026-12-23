<template>
  <main class="page" v-if="project">
    <section class="card">
      <div class="banner">
        <div>现在在：{{ stepText }}</div>
        <div>系统：{{ project.status }}</div>
        <div>你现在只需要：{{ userNeed }}</div>
        <div>下一步：{{ nextText }}</div>
      </div>
      <p v-if="error" class="muted">{{ error }}</p>
      <p v-if="payload.last_error" class="muted">{{ payload.last_error }}</p>
      <p v-if="fallbackNote" class="muted">{{ fallbackNote }}</p>
    </section>

    <section class="card" v-if="payload.plan">
      <h2>看策划</h2>
      <pre class="plain">{{ payload.plan }}</pre>
    </section>

    <section class="card">
      <h2>确认剧本</h2>
      <textarea v-model="script" rows="14" @input="dirty = true"></textarea>
      <div class="row" style="margin-top: 10px">
        <button class="secondary" @click="saveScript">保存修改</button>
        <button class="secondary" @click="revert">退回上一版</button>
        <button @click="confirmScript" :disabled="payload.script_confirmed || !script.trim()">确认剧本</button>
      </div>
    </section>

    <section class="card" v-if="payload.script_confirmed">
      <h2>分镜和试看</h2>
      <button v-if="!payload.storyboard?.length" @click="makeStoryboard" :disabled="busy">写出分镜</button>
      <div v-if="payload.storyboard?.length">
        <div v-for="shot in payload.storyboard" :key="shot.id" class="card">
          <strong>{{ shot.id }}</strong> · {{ shot.visual }}
          <div class="muted">{{ shot.duration }} 秒 · {{ shotStatus(shot.id) }}</div>
          <div class="muted" v-if="shot.route">路线：{{ shot.route }}</div>
        </div>
        <button @click="makePreview" :disabled="busy">做出试看</button>
      </div>
      <video v-if="files.preview" :src="files.preview" controls></video>
      <div class="row" v-if="files.preview">
        <button @click="confirmPreview" :disabled="payload.preview_confirmed">确认预览</button>
      </div>
    </section>

    <section class="card" v-if="payload.preview_confirmed">
      <h2>正式生成</h2>
      <p>这次要生成 {{ payload.generate_plan?.shot_count || payload.storyboard?.length }} 个镜头。</p>
      <p>其中要调用模型的镜头：{{ payload.generate_plan?.model_shots ?? 0 }} 个。档位：成片档。</p>
      <button @click="generate" :disabled="busy">开始正式生成</button>
      <video v-if="files.picture && !files.film" :src="files.picture" controls></video>
    </section>

    <section class="card" v-if="files.picture || payload.voice_status">
      <h2>配音</h2>
      <p v-if="voiceReason" class="muted">{{ voiceReason }}</p>
      <p v-else class="muted">正式配音前先试听。试听用确认稿里的旁白或对白。</p>
      <button @click="listenVoice" :disabled="busy || !files.picture">试听配音</button>
      <audio v-if="files.voice_preview" :src="files.voice_preview" controls></audio>
      <div class="row" style="margin-top: 10px">
        <button @click="makeVoice" :disabled="busy || !payload.voice_preview_done">正式配音</button>
      </div>
      <audio v-if="files.voice" :src="files.voice" controls></audio>
    </section>

    <section class="card" v-if="payload.voice_done">
      <h2>字幕</h2>
      <p class="muted">字幕文字来自确认稿旁白或对白。时间轴由本机识别后对齐。校对页放到主流程稳定后再做，这一期先看字幕再烧进画面。</p>
      <button @click="makeSubtitles" :disabled="busy">做出字幕时间轴</button>
      <ol v-if="subtitleCues.length">
        <li v-for="(cue, index) in subtitleCues" :key="index">{{ cue.start }}–{{ cue.end }} 秒 · {{ cue.text }}</li>
      </ol>
      <button v-if="payload.subtitles_ready && !files.film" @click="assembleFilm" :disabled="busy">看过字幕后烧进成片</button>
    </section>

    <section class="card" v-if="files.film">
      <h2>看成片</h2>
      <video :src="files.film" controls></video>
      <button @click="confirmFilm" :disabled="payload.film_confirmed">确认成片</button>
    </section>

    <section class="card" v-if="payload.film_confirmed">
      <h2>导出</h2>
      <label>水印文字</label>
      <input v-model="watermark" placeholder="给样片加上的水印" />
      <div class="row" style="margin-top: 10px">
        <button @click="exportSample">导出样片</button>
        <button class="secondary" @click="exportFilm">导出成片</button>
      </div>
      <video v-if="files.sample" :src="files.sample" controls></video>
      <video v-if="files.export" :src="files.export" controls></video>
      <p class="muted" v-if="payload.watermark_reason">{{ payload.watermark_reason }}</p>
      <p v-if="payload.sample_file">样片：{{ payload.sample_file }}</p>
      <p v-if="payload.export_file">成片：{{ payload.export_file }}</p>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from "vue";
import { useRoute } from "vue-router";
import { api } from "../api/client";

type Project = {
  id: string;
  status: string;
  step: string;
  payload: Record<string, unknown>;
  files: Record<string, string>;
  voice_status?: { ready?: boolean; reason?: string };
};

const route = useRoute();
const project = ref<Project | null>(null);
const script = ref("");
const error = ref("");
const busy = ref(false);
const watermark = ref("");
const dirty = ref(false);
let timer: number | undefined;

const payload = computed(() => (project.value?.payload || {}) as Record<string, any>);
const files = computed(() => project.value?.files || {});

const stepText = computed(() => {
  const map: Record<string, string> = {
    input: "第 1 步，共 7 步：开始",
    script: "第 3 步，共 7 步：确认剧本",
    storyboard: "第 4 步，共 7 步：看分镜和试看",
    preview: "第 4 步，共 7 步：看分镜和试看",
    generate: "第 5 步，共 7 步：正式生成",
    film: "第 6 步，共 7 步：看成片",
    export: "第 7 步，共 7 步：导出",
  };
  return map[project.value?.step || ""] || project.value?.step || "";
});
const userNeed = computed(() => {
  if (!payload.value.script_confirmed) return "看一遍剧本，可以改字，满意后点确认剧本";
  if (!payload.value.preview_confirmed) return "看试看画面，满意后点确认预览";
  if (!files.value.picture) return "开始正式生成画面";
  if (!payload.value.voice_preview_done) return "先试听配音";
  if (!payload.value.voice_done) return "试听后开始正式配音";
  if (!payload.value.subtitles_ready) return "做出字幕并先看一遍";
  if (!files.value.film) return "看过字幕后烧进成片";
  if (!payload.value.film_confirmed) return "看成片，满意后点确认成片";
  return "选择水印并导出";
});
const nextText = computed(() => {
  if (!payload.value.script_confirmed) return "确认后才会写分镜，并且还不会正式生成";
  if (!payload.value.preview_confirmed) return "确认预览后才正式生成";
  if (!files.value.film) return "配音和字幕做完后才能看成片";
  if (!payload.value.film_confirmed) return "确认成片后才能导出";
  return "可以导出样片或成片";
});
const voiceReason = computed(() => {
  const status = (project.value as Project | null)?.voice_status || payload.value.voice_status;
  return status && !status.ready ? String(status.reason || "") : "";
});
const subtitleCues = computed(() => payload.value.subtitles?.cues || []);
const fallbackNote = computed(() => {
  const note = payload.value.plan_model?.fallback_note || payload.value.script_model?.fallback_note;
  return note ? String(note) : "";
});

function shotStatus(id: string) {
  const item = payload.value.shots?.[id];
  if (!item) return "待生成";
  const extra = item.error ? ` · ${item.error}` : "";
  const engine = item.engine ? ` · ${item.engine}` : "";
  return `${item.status} ${item.progress || 0}%${engine}${extra}`;
}

async function load(keepScript = false) {
  project.value = await api<Project>("/api/projects/" + route.params.id);
  if (!keepScript || !dirty.value) {
    script.value = String(payload.value.script || "");
  }
}

async function run(path: string, body?: unknown) {
  error.value = "";
  busy.value = true;
  try {
    project.value = await api<Project>(path, {
      method: "POST",
      body: body ? JSON.stringify(body) : undefined,
    });
    dirty.value = false;
    script.value = String(payload.value.script || script.value);
  } catch (err) {
    error.value = err instanceof Error ? err.message : "操作失败";
  } finally {
    busy.value = false;
  }
}

const saveScript = () => run(`/api/projects/${route.params.id}/script`, { text: script.value });
const revert = () => run(`/api/projects/${route.params.id}/revert`);
const confirmScript = () => run(`/api/projects/${route.params.id}/confirm-script`);
const makeStoryboard = () => run(`/api/projects/${route.params.id}/storyboard`);
const makePreview = () => run(`/api/projects/${route.params.id}/preview`);
const confirmPreview = () => run(`/api/projects/${route.params.id}/confirm-preview`);
const generate = () => run(`/api/projects/${route.params.id}/generate`);
const listenVoice = () => run(`/api/projects/${route.params.id}/voice-preview`);
const makeVoice = () => run(`/api/projects/${route.params.id}/voice`);
const makeSubtitles = () => run(`/api/projects/${route.params.id}/subtitles`);
const assembleFilm = () => run(`/api/projects/${route.params.id}/assemble`);
const confirmFilm = () => run(`/api/projects/${route.params.id}/confirm-film`);
const exportSample = () => run(`/api/projects/${route.params.id}/export`, { sample: true, watermark_text: watermark.value });
const exportFilm = () => run(`/api/projects/${route.params.id}/export`, { sample: false, watermark_text: "" });

onMounted(async () => {
  const settings = await api<{ watermark_text: string }>("/api/settings");
  watermark.value = settings.watermark_text || "";
  await load();
  timer = window.setInterval(() => {
    void load(true);
  }, 2000);
});
onUnmounted(() => {
  if (timer) window.clearInterval(timer);
});
</script>
