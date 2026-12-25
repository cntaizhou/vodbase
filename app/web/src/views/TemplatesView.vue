<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>{{ t("templates.title") }}</h1>
        <p class="muted">{{ t("templates.lead") }}</p>
      </div>
    </div>
    <section class="card">
      <div class="filters">
        <label>{{ t("templates.category") }}
          <select v-model="category" @change="reload(1)">
            <option value="">{{ t("templates.all") }}</option>
            <option value="社媒视频">{{ t("kind.social") }}</option>
            <option value="宣传广告">{{ t("kind.promo") }}</option>
            <option value="剧情影像">{{ t("kind.drama") }}</option>
            <option value="平面作品">{{ t("kind.graphic") }}</option>
          </select>
        </label>
        <label>{{ t("templates.topic") }}
          <select v-model="topic" @change="reload(1)">
            <option value="">{{ t("templates.all") }}</option>
            <option v-for="item in topics" :key="item.id" :value="item.id">{{ topicName(item.id, isEnglish() ? item.titleEn : item.titleZh) }}</option>
          </select>
        </label>
        <label>{{ t("templates.kind") }}
          <select v-model="kind" @change="reload(1)">
            <option value="">{{ t("templates.all") }}</option>
            <option value="video">{{ t("templates.video") }}</option>
            <option value="image">{{ t("templates.image") }}</option>
          </select>
        </label>
        <label>{{ t("templates.ratio") }}
          <select v-model="ratio" @change="reload(1)">
            <option value="">{{ t("templates.all") }}</option>
            <option v-for="item in ratios" :key="item" :value="item">{{ item }}</option>
          </select>
        </label>
        <label>{{ t("templates.tag") }}
          <input v-model="tag" @change="reload(1)" />
        </label>
        <label>{{ t("templates.search") }}
          <input v-model="q" :placeholder="t('templates.searchPh')" @keyup.enter="reload(1)" />
        </label>
      </div>
      <div class="row" style="margin-top: 12px">
        <button class="secondary" @click="reload(1)">{{ t("templates.search") }}</button>
        <button v-if="admin" class="secondary" @click="askCovers">{{ t("templates.covers") }}</button>
      </div>
      <p v-if="coverNote" class="muted">{{ coverNote }}</p>
      <div v-if="coverAsk" class="banner">
        <p>{{ t("templates.coversAsk", { calls: coverCalls }) }}</p>
        <button @click="generateCovers">{{ t("templates.coversConfirm") }}</button>
      </div>
    </section>

    <section v-if="!current" class="card">
      <p v-if="!items.length" class="empty-note">{{ t("templates.empty") }}</p>
      <div class="style-grid">
        <button v-for="item in items" :key="item.id" class="card text-card" @click="open(item.id)">
          <img v-if="item.cover" :src="item.cover" :alt="titleOf(item)" />
          <strong>{{ titleOf(item) }}</strong>
          <div class="muted">{{ topicName(item.topic) }} · {{ item.ratio }} · {{ item.kind === "image" ? t("templates.image") : t("templates.video") }}</div>
        </button>
      </div>
      <div class="row" style="margin-top: 12px">
        <button class="secondary" :disabled="page <= 1" @click="reload(page - 1)">{{ t("templates.prev") }}</button>
        <span class="muted">{{ t("templates.page", { page, pages }) }}</span>
        <button class="secondary" :disabled="page >= pages" @click="reload(page + 1)">{{ t("templates.next") }}</button>
      </div>
    </section>

    <section v-else class="card">
      <button class="secondary small" @click="current = null">← {{ t("templates.back") }}</button>
      <h2 style="margin-top: 12px">{{ titleOf(current) }}</h2>
      <p class="muted">{{ topicName(current.topic) }} · {{ current.ratio }} · {{ current.kind === "image" ? t("templates.image") : t("templates.video") }}</p>
      <p class="muted">{{ (isEnglish() ? current.tagsEn : current.tagsZh).join(" · ") }}</p>
      <p v-if="current.kind === 'image'" class="muted">{{ t("templates.imageNote") }}</p>
      <p class="muted">{{ t("templates.durationNote") }}</p>
      <div class="row">
        <button class="secondary" @click="promptLang = 'zh'">{{ t("templates.promptZh") }}</button>
        <button class="secondary" @click="promptLang = 'en'">{{ t("templates.promptEn") }}</button>
        <button class="secondary" @click="copyPrompt">{{ t("templates.copy") }}</button>
      </div>
      <pre class="plain">{{ promptLang === "en" ? current.promptEn : current.promptZh }}</pre>
      <label class="row" style="margin-top: 10px">
        <input v-model="keepSingle" type="checkbox" />
        {{ t("templates.keepSingle") }}
      </label>
      <div class="row" style="margin-top: 10px">
        <button @click="applyNew">{{ t("templates.applyNew") }}</button>
        <button class="secondary" @click="saveMine">{{ t("templates.saveMine") }}</button>
      </div>
      <label>{{ t("templates.project") }}</label>
      <select v-model="projectId">
        <option value="">{{ t("templates.all") }}</option>
        <option v-for="item in projects" :key="item.id" :value="item.id">{{ item.name }}</option>
      </select>
      <label>{{ t("templates.shot") }}</label>
      <input v-model="shotId" placeholder="S01" />
      <button class="secondary" style="margin-top: 10px" @click="applyShot" :disabled="!projectId || !shotId">{{ t("templates.applyShot") }}</button>
      <p v-if="message" class="muted">{{ message }}</p>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api } from "../api/client";
import { isEnglish, t, topicName } from "../i18n";

type Topic = { id: string; titleZh: string; titleEn: string };
type Item = {
  id: string;
  kind: string;
  topic: string;
  ratio: string;
  titleZh: string;
  titleEn: string;
  tagsZh: string[];
  tagsEn: string[];
  cover?: string;
  promptZh?: string;
  promptEn?: string;
};

const router = useRouter();
const topics = ref<Topic[]>([]);
const items = ref<Item[]>([]);
const projects = ref<{ id: string; name: string }[]>([]);
const current = ref<Item | null>(null);
const category = ref("");
const topic = ref("");
const kind = ref("");
const ratio = ref("");
const tag = ref("");
const q = ref("");
const page = ref(1);
const pages = ref(1);
const admin = ref(false);
const promptLang = ref(isEnglish() ? "en" : "zh");
const keepSingle = ref(false);
const projectId = ref("");
const shotId = ref("");
const message = ref("");
const coverNote = ref("");
const coverAsk = ref(false);
const coverCalls = ref(0);
const ratios = ["9:16", "16:9", "4:3", "1:1", "3:4"];

function titleOf(item: Item) {
  return isEnglish() ? item.titleEn || item.titleZh : item.titleZh || item.titleEn;
}

async function reload(nextPage = 1) {
  const params = new URLSearchParams({
    category: category.value,
    topic: topic.value,
    kind: kind.value,
    ratio: ratio.value,
    tag: tag.value,
    q: q.value,
    page: String(nextPage),
    page_size: "12",
  });
  const data = await api<{ topics: Topic[]; items: Item[]; page: number; pages: number; admin?: boolean }>(
    "/api/templates?" + params.toString(),
  );
  topics.value = data.topics || [];
  items.value = data.items || [];
  page.value = data.page;
  pages.value = data.pages;
  admin.value = Boolean(data.admin);
}

async function open(id: string) {
  current.value = await api<Item>("/api/templates/" + encodeURIComponent(id));
  message.value = "";
}

async function copyPrompt() {
  if (!current.value) return;
  const text = promptLang.value === "en" ? current.value.promptEn || "" : current.value.promptZh || "";
  await navigator.clipboard.writeText(text);
  message.value = t("templates.copied");
}

async function applyNew() {
  if (!current.value) return;
  const created = await api<{ id: string }>("/api/templates/apply", {
    method: "POST",
    body: JSON.stringify({
      template_id: current.value.id,
      language: promptLang.value,
      keep_single_take: keepSingle.value,
      write: true,
    }),
  });
  router.push(`/project/${created.id}/studio/home`);
}

async function applyShot() {
  if (!current.value) return;
  await api("/api/projects/" + projectId.value + "/apply-template", {
    method: "POST",
    body: JSON.stringify({ template_id: current.value.id, shot_id: shotId.value, language: promptLang.value }),
  });
  router.push(`/project/${projectId.value}/studio/home`);
}

async function saveMine() {
  if (!current.value) return;
  await api("/api/templates/save", {
    method: "POST",
    body: JSON.stringify({ template_id: current.value.id }),
  });
  message.value = t("templates.saved");
}

async function askCovers() {
  const data = await api<{ calls: number }>("/api/templates/covers/estimate");
  coverCalls.value = data.calls;
  coverAsk.value = true;
  coverNote.value = "";
}

async function generateCovers() {
  await api("/api/templates/covers/generate", {
    method: "POST",
    body: JSON.stringify({ confirm: true }),
  });
  coverAsk.value = false;
  coverNote.value = t("templates.coversDone");
  await reload(page.value);
}

onMounted(async () => {
  await reload(1);
  projects.value = await api("/api/projects");
});
</script>
