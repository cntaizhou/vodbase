<template>
  <section class="card agent">
    <div class="agent-head">
      <span class="agent-avatar">陈</span>
      <div class="agent-head-text">
        <h2>{{ t("agent.title") }}</h2>
        <p class="muted agent-lead">{{ t("agent.lead") }}</p>
      </div>
    </div>
    <p v-if="waiting" class="banner agent-note">{{ waiting }}</p>
    <p v-if="visionNote" class="muted">{{ visionNote }}</p>
    <div class="chat-log">
      <div v-for="(item, index) in messages" :key="index" class="chat-line" :class="item.role">
        <strong>{{ item.role === "agent" ? t("agent.name") : t("agent.me") }}</strong>
        <div>{{ item.text }}</div>
      </div>
    </div>
    <div class="chat-composer">
      <t-textarea
        v-model="draft"
        :autosize="{ minRows: 3, maxRows: 7 }"
        :placeholder="t('agent.placeholder')"
        @keydown.enter.exact.prevent="send"
      />
      <div class="row chat-toolbar">
        <label class="muted attach-label">
          {{ t("agent.attach") }}
          <input type="file" multiple accept="image/*,.txt,.md,.json,.doc,.docx" @change="onFiles" />
        </label>
        <div class="row" style="gap: 6px; margin-left: auto">
          <t-button theme="default" variant="outline" size="small" v-if="projectId" @click="stop" :disabled="busy">{{ t("agent.stop") }}</t-button>
          <t-button theme="primary" variant="base" size="small" @click="send" :disabled="busy || (!draft.trim() && !attachments.length)">{{ t("agent.send") }}</t-button>
        </div>
      </div>
    </div>
    <p v-if="attachments.length" class="muted">{{ t("agent.attached", { names: attachments.map((item) => item.name).join("、") }) }}</p>
    <p v-if="error" class="muted">{{ error }}</p>
    <details v-if="ops.length" style="margin-top: 10px">
      <summary>{{ t("agent.ops") }}</summary>
      <div v-for="item in ops" :key="item.id" class="muted">{{ item.created_at }} · {{ item.actor }} · {{ item.action }} · {{ item.reason }}</div>
      <router-link v-if="projectId" class="muted" to="/ops">{{ t("agent.allOps") }}</router-link>
    </details>
  </section>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from "vue";
import { api } from "../api/client";
import { t } from "../i18n";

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
type ChatAttachment = { name: string; text: string; image?: string; file_data?: string };
const attachments = ref<ChatAttachment[]>([]);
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

function readFileBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("附件读不出来"));
    reader.readAsDataURL(file);
  });
}

async function onFiles(event: Event) {
  const input = event.target as HTMLInputElement;
  const files = Array.from(input.files || []);
  const next: ChatAttachment[] = [];
  error.value = "";
  for (const file of files) {
    const lower = file.name.toLowerCase();
    if (file.type.startsWith("image/")) {
      const image = await readImage(file);
      next.push({ name: file.name, text: "", image });
      continue;
    }
    if (lower.endsWith(".doc") || lower.endsWith(".docx")) {
      if (file.size > 20 * 1024 * 1024) {
        error.value = `《${file.name}》超过 20 MB，请压缩或只附需要的章节。`;
        continue;
      }
      try {
        const data = await readFileBase64(file);
        next.push({ name: file.name, text: "", file_data: data });
      } catch {
        error.value = `《${file.name}》读不出来，请换一份文件。`;
      }
      continue;
    }
    const text = await file.text();
    next.push({ name: file.name, text: text.slice(0, 20000) });
  }
  attachments.value = next;
  input.value = "";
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
    error.value = err instanceof Error ? err.message : t("agent.sendFailed");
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
