<template>
  <section class="card agent">
    <h2>陈景天</h2>
    <p class="muted">我是陈景天。你可以用对话做作品。确认剧本、确认预览、确认成片还是要你点头。需要固定角色时，还会先请你确认头部渲染图，再确认全身渲染图。原来的分步流程也可以继续用。</p>
    <p v-if="waiting" class="muted">{{ waiting }}</p>
    <p v-if="visionNote" class="muted">{{ visionNote }}</p>
    <div class="chat-log">
      <div v-for="(item, index) in messages" :key="index" class="chat-line" :class="item.role">
        <strong>{{ item.role === "agent" ? "陈景天" : "我" }}</strong>
        <div>{{ item.text }}</div>
      </div>
    </div>
    <textarea v-model="draft" rows="3" placeholder="例如：做一部 8 秒的湖畔茶宣传广告" @keydown.enter.exact.prevent="send"></textarea>
    <div class="row" style="margin-top: 10px">
      <label class="muted">附上图片、剧本或小说
        <input type="file" multiple accept="image/*,.txt,.md,.json" @change="onFiles" />
      </label>
      <button @click="send" :disabled="busy || (!draft.trim() && !attachments.length)">发送</button>
      <button class="secondary" v-if="projectId" @click="stop" :disabled="busy">叫停</button>
    </div>
    <p v-if="attachments.length" class="muted">已附上：{{ attachments.map((item) => item.name).join("、") }}</p>
    <p v-if="error" class="muted">{{ error }}</p>
    <details v-if="ops.length" style="margin-top: 12px">
      <summary>操作记录</summary>
      <div v-for="item in ops" :key="item.id" class="muted">{{ item.created_at }} · {{ item.actor }} · {{ item.action }} · {{ item.reason }}</div>
    </details>
  </section>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from "vue";
import { api } from "../api/client";

const props = defineProps<{ projectId?: string }>();
const emit = defineEmits<{ updated: [projectId: string] }>();

type ChatItem = { role: string; text: string };
type ChatState = {
  name: string;
  project_id: string;
  messages: ChatItem[];
  waiting?: string;
  vision_note?: string;
  ops?: { id: number; created_at: string; actor: string; action: string; reason: string }[];
};

const messages = ref<ChatItem[]>([]);
const draft = ref("");
const error = ref("");
const busy = ref(false);
const waiting = ref("");
const visionNote = ref("");
const ops = ref<NonNullable<ChatState["ops"]>>([]);
const projectId = ref(props.projectId || "");
const attachments = ref<{ name: string; text: string; image?: string }[]>([]);
let timer: number | undefined;

async function readImage(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, 1280 / bitmap.width, 720 / bitmap.height);
  const width = Math.max(1, Math.round(bitmap.width * scale));
  const height = Math.max(1, Math.round(bitmap.height * scale));
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  ctx?.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();
  return canvas.toDataURL("image/jpeg", 0.82);
}

async function onFiles(event: Event) {
  const input = event.target as HTMLInputElement;
  const files = Array.from(input.files || []);
  const next: { name: string; text: string; image?: string }[] = [];
  for (const file of files) {
    if (file.type.startsWith("image/")) {
      const image = await readImage(file);
      next.push({ name: file.name, text: "", image });
      continue;
    }
    const text = await file.text();
    next.push({ name: file.name, text: text.slice(0, 8000) });
  }
  attachments.value = next;
}

async function load() {
  const query = projectId.value ? `?project_id=${encodeURIComponent(projectId.value)}` : "";
  const data = await api<ChatState>("/api/agent/chat" + query);
  messages.value = data.messages || [];
  waiting.value = data.waiting || "";
  visionNote.value = data.vision_note || "";
  ops.value = data.ops || [];
  if (data.project_id) projectId.value = data.project_id;
}

async function send() {
  error.value = "";
  busy.value = true;
  const text = draft.value.trim();
  try {
    const data = await api<ChatState>("/api/agent/chat", {
      method: "POST",
      body: JSON.stringify({ text, project_id: projectId.value, attachments: attachments.value }),
    });
    draft.value = "";
    attachments.value = [];
    messages.value = data.messages || [];
    waiting.value = data.waiting || "";
    visionNote.value = data.vision_note || "";
    ops.value = data.ops || [];
    if (data.project_id) {
      projectId.value = data.project_id;
      emit("updated", data.project_id);
    }
  } catch (err) {
    error.value = err instanceof Error ? err.message : "这句话没有发出去";
  } finally {
    busy.value = false;
  }
}

async function stop() {
  if (!projectId.value) return;
  await api("/api/agent/stop", { method: "POST", body: JSON.stringify({ text: "停", project_id: projectId.value }) });
  await load();
}

watch(
  () => props.projectId,
  (value) => {
    projectId.value = value || "";
    void load();
  },
);

onMounted(async () => {
  await load();
  timer = window.setInterval(() => {
    void load();
  }, 2500);
});
onUnmounted(() => {
  if (timer) window.clearInterval(timer);
});
</script>
