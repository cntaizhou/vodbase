<template>
  <main class="page">
    <div class="page-head">
      <div>
        <h1>{{ t("templates.title") }}</h1>
        <p class="muted">{{ t("templates.lead") }}</p>
      </div>
    </div>
    <section class="card tp-filters">
      <div class="tp-search">
        <span class="tp-search-icon" aria-hidden="true">
          <t-icon name="search" size="16px" />
        </span>
        <t-input v-model="q" class="tp-search-input" :placeholder="t('templates.searchPh')" clearable @enter="reload(1)" />
        <t-button theme="primary" size="small" @click="reload(1)">{{ t("templates.search") }}</t-button>
      </div>
      <div class="tp-filter-row">
        <span class="tp-filter-label">{{ t("templates.category") }}</span>
        <div class="tp-chip-wrap">
          <button class="tp-chip" :class="{ active: !categories.length }" type="button" @click="clear('categories')">
            {{ t("templates.all") }} <em>{{ stats.total }}</em>
          </button>
          <button
            v-for="item in categoryOptions"
            :key="'c-' + item.name"
            class="tp-chip"
            :class="{ active: categories.includes(item.name) }"
            type="button"
            @click="toggle('categories', item.name)"
          >
            {{ kindName(item.id, item.name) }} <em>{{ item.count }}</em>
          </button>
        </div>
      </div>
      <div class="tp-filter-row">
        <span class="tp-filter-label">{{ t("templates.topic") }}</span>
        <div class="tp-chip-wrap">
          <button class="tp-chip" :class="{ active: !topics.length }" type="button" @click="clear('topics')">
            {{ t("templates.all") }} <em>{{ stats.total }}</em>
          </button>
          <button
            v-for="item in topicOptions"
            :key="'t-' + item.id"
            class="tp-chip"
            :class="{ active: topics.includes(item.id) }"
            type="button"
            @click="toggle('topics', item.id)"
          >
            {{ topicName(item.id, isEnglish() ? item.titleEn : item.titleZh) }} <em>{{ item.count }}</em>
          </button>
        </div>
      </div>
      <div class="tp-filter-row">
        <span class="tp-filter-label">{{ t("templates.kind") }}</span>
        <div class="tp-chip-wrap">
          <button class="tp-chip" :class="{ active: !kinds.length }" type="button" @click="clear('kinds')">
            {{ t("templates.all") }} <em>{{ stats.total }}</em>
          </button>
          <button class="tp-chip" :class="{ active: kinds.includes('video') }" type="button" @click="toggle('kinds', 'video')">
            {{ t("templates.video") }} <em>{{ stats.video }}</em>
          </button>
          <button class="tp-chip" :class="{ active: kinds.includes('image') }" type="button" @click="toggle('kinds', 'image')">
            {{ t("templates.image") }} <em>{{ stats.image }}</em>
          </button>
        </div>
      </div>
      <div class="tp-filter-row">
        <span class="tp-filter-label">{{ t("templates.ratio") }}</span>
        <div class="tp-chip-wrap">
          <button class="tp-chip" :class="{ active: !ratios.length }" type="button" @click="clear('ratios')">
            {{ t("templates.all") }}
          </button>
          <button
            v-for="item in ratioOptions"
            :key="'r-' + item.name"
            class="tp-chip"
            :class="{ active: ratios.includes(item.name) }"
            type="button"
            @click="toggle('ratios', item.name)"
          >
            {{ item.name }} <em>{{ item.count }}</em>
          </button>
        </div>
      </div>
      <div class="tp-filter-row">
        <span class="tp-filter-label">{{ t("templates.tag") }}</span>
        <div class="tp-chip-wrap">
          <button class="tp-chip" :class="{ active: !tags.length }" type="button" @click="clear('tags')">
            {{ t("templates.all") }}
          </button>
          <button
            v-for="item in visibleTags"
            :key="'g-' + item.name"
            class="tp-chip"
            :class="{ active: tags.includes(item.name) }"
            type="button"
            @click="toggle('tags', item.name)"
          >
            {{ item.name }} <em>{{ item.count }}</em>
          </button>
          <button v-if="tagOptions.length > TAG_LIMIT" class="tp-chip tp-chip-more" type="button" @click="showAllTags = !showAllTags">
            {{ showAllTags ? t("templates.tagsLess") : t("templates.tagsMore", { n: tagOptions.length - TAG_LIMIT }) }}
          </button>
        </div>
      </div>
      <div class="tp-result-bar">
        <span class="muted">
          {{ t("templates.stats", { total: stats.total, video: stats.video, image: stats.image }) }}
          <span v-if="hasFilter"> · {{ t("templates.matched", { matched: total }) }}</span>
          · {{ t("templates.multiHint") }}
        </span>
        <div class="row" style="gap: 8px">
          <t-button theme="default" variant="outline" size="small" :disabled="!hasFilter" @click="resetFilters">{{ t("templates.reset") }}</t-button>
          <t-button theme="default" variant="outline" size="small" v-if="admin" :disabled="coverBusy" @click="askCovers">{{ t("templates.covers") }}</t-button>
        </div>
      </div>
      <p v-if="coverNote" class="muted">{{ coverNote }}</p>
      <div v-if="coverAsk" class="banner">
        <p>{{ t("templates.coversAsk", { calls: coverCalls, model: coverModel, cost: coverCost }) }}</p>
        <div class="row" style="flex-wrap: wrap">
          <t-button theme="primary" variant="base" :disabled="coverBusy" :loading="coverBusy" @click="generateCovers(1)">{{ t("templates.coversOne") }}</t-button>
          <t-button theme="default" variant="outline" :disabled="coverBusy" @click="generateCovers(0)">{{ t("templates.coversAll", { calls: coverCalls }) }}</t-button>
          <t-button theme="default" variant="text" :disabled="coverBusy" @click="coverAsk = false">{{ t("templates.coversCancel") }}</t-button>
        </div>
      </div>
    </section>

    <section v-if="!current" class="card">
      <p v-if="!items.length" class="empty-note">{{ t("templates.empty") }}</p>
      <div class="style-grid">
        <button v-for="item in items" :key="item.id" type="button" class="card template-card" @click="open(item.id)">
          <div class="template-cover" :class="{ empty: !item.cover }">
            <img v-if="item.cover" :src="item.cover" :alt="titleOf(item)" loading="lazy" />
            <div v-else class="template-cover-fallback">
              <span class="template-topic-name">{{ topicName(item.topic) }}</span>
              <span class="template-ratio-badge">{{ item.ratio }}</span>
            </div>
            <span class="template-kind-badge">{{ item.kind === "image" ? t("templates.image") : t("templates.video") }}</span>
          </div>
          <strong class="template-title">{{ titleOf(item) }}</strong>
          <div class="muted template-meta">{{ topicName(item.topic) }} · {{ item.ratio }}</div>
          <div class="template-tags">
            <span v-for="name in displayTags(item)" :key="name" class="status-pill">{{ name }}</span>
          </div>
        </button>
      </div>
      <div class="row" style="margin-top: 12px">
        <t-button theme="default" variant="outline" :disabled="page <= 1" @click="reload(page - 1)">{{ t("templates.prev") }}</t-button>
        <span class="muted">{{ t("templates.page", { page, pages }) }}</span>
        <t-button theme="default" variant="outline" :disabled="page >= pages" @click="reload(page + 1)">{{ t("templates.next") }}</t-button>
      </div>
    </section>

    <section v-else class="card">
      <t-button theme="default" variant="outline" size="small" @click="current = null">← {{ t("templates.back") }}</t-button>
      <h2 style="margin-top: 12px">{{ titleOf(current) }}</h2>
      <img v-if="current.cover" :src="current.cover" :alt="titleOf(current)" class="template-detail-cover" />
      <p class="muted">{{ topicName(current.topic) }} · {{ current.ratio }} · {{ current.kind === "image" ? t("templates.image") : t("templates.video") }}</p>
      <p class="muted">{{ currentTags(current).join(" · ") }}</p>
      <p v-if="current.kind === 'image'" class="muted">{{ t("templates.imageNote") }}</p>
      <p class="muted">{{ t("templates.durationNote") }}</p>
      <div class="row">
        <t-button theme="default" variant="outline" @click="promptLang = 'zh'">{{ t("templates.promptZh") }}</t-button>
        <t-button theme="default" variant="outline" @click="promptLang = 'en'">{{ t("templates.promptEn") }}</t-button>
        <t-button theme="default" variant="outline" @click="copyPrompt">{{ t("templates.copy") }}</t-button>
      </div>
      <pre class="plain">{{ promptLang === "en" ? current.promptEn : current.promptZh }}</pre>
      <t-checkbox v-model="keepSingle" style="margin-top: 10px">{{ t("templates.keepSingle") }}</t-checkbox>
      <div class="row" style="margin-top: 10px">
        <t-button theme="primary" variant="base" @click="applyNew">{{ t("templates.applyNew") }}</t-button>
        <t-button theme="default" variant="outline" @click="saveMine">{{ t("templates.saveMine") }}</t-button>
      </div>
      <label>{{ t("templates.project") }}</label>
      <t-select :placeholder="t('templates.all')" v-model="projectId">
        <t-option value="">{{ t("templates.all") }}</t-option>
        <t-option v-for="item in projects" :key="item.id" :value="item.id">{{ item.name }}</t-option>
      </t-select>
      <label>{{ t("templates.shot") }}</label>
      <t-input v-model="shotId" placeholder="S01" />
      <t-button theme="default" variant="outline" style="margin-top: 10px" @click="applyShot" :disabled="!projectId || !shotId">{{ t("templates.applyShot") }}</t-button>
      <p v-if="message" class="muted">{{ message }}</p>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, type Ref } from "vue";
import { useRouter } from "vue-router";
import { api } from "../api/client";
import { isEnglish, kindName, t, topicName } from "../i18n";

type Topic = { id: string; titleZh: string; titleEn: string; reserved?: boolean; count?: number };
type Category = { id: string; name: string; count: number };
type TagOption = { name: string; count: number };
type RatioOption = { name: string; count: number };
type Stats = { total: number; video: number; image: number };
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
type ListResponse = {
  topics: Topic[];
  categories: Category[];
  tags: TagOption[];
  ratios: RatioOption[];
  stats: Stats;
  items: Item[];
  total: number;
  page: number;
  pages: number;
  admin?: boolean;
};

const TAG_LIMIT = 24;
const router = useRouter();
const topicList = ref<Topic[]>([]);
const categoryOptions = ref<Category[]>([]);
const tagOptions = ref<TagOption[]>([]);
const ratioOptions = ref<RatioOption[]>([]);
const stats = reactive<Stats>({ total: 0, video: 0, image: 0 });
const items = ref<Item[]>([]);
const projects = ref<{ id: string; name: string }[]>([]);
const current = ref<Item | null>(null);
const categories = ref<string[]>([]);
const topics = ref<string[]>([]);
const kinds = ref<string[]>([]);
const ratios = ref<string[]>([]);
const tags = ref<string[]>([]);
const q = ref("");
const showAllTags = ref(false);
const page = ref(1);
const pages = ref(1);
const total = ref(0);
const admin = ref(false);
const promptLang = ref(isEnglish() ? "en" : "zh");
const keepSingle = ref(false);
const projectId = ref("");
const shotId = ref("");
const message = ref("");
const coverNote = ref("");
const coverAsk = ref(false);
const coverCalls = ref(0);
const coverModel = ref("");
const coverCost = ref("0.00");
const coverBusy = ref(false);

const topicOptions = computed(() => topicList.value.filter((item) => (item.count ?? 0) > 0));
const visibleTags = computed(() => (showAllTags.value ? tagOptions.value : tagOptions.value.slice(0, TAG_LIMIT)));
const hasFilter = computed(
  () =>
    Boolean(categories.value.length || topics.value.length || kinds.value.length || ratios.value.length || tags.value.length || q.value.trim()),
);

function titleOf(item: Item) {
  return isEnglish() ? item.titleEn || item.titleZh : item.titleZh || item.titleEn;
}

function currentTags(item: Item) {
  const picked = isEnglish() ? item.tagsEn : item.tagsZh;
  return picked.length ? picked : item.tagsZh || [];
}

function displayTags(item: Item) {
  return currentTags(item).slice(0, 3);
}

async function reload(nextPage = 1) {
  const params = new URLSearchParams({
    category: categories.value.join(","),
    topic: topics.value.join(","),
    kind: kinds.value.join(","),
    ratio: ratios.value.join(","),
    tag: tags.value.join(","),
    q: q.value,
    page: String(nextPage),
    page_size: "24",
  });
  const data = await api<ListResponse>("/api/templates?" + params.toString());
  topicList.value = data.topics || [];
  categoryOptions.value = data.categories || [];
  tagOptions.value = data.tags || [];
  ratioOptions.value = data.ratios || [];
  stats.total = data.stats?.total ?? 0;
  stats.video = data.stats?.video ?? 0;
  stats.image = data.stats?.image ?? 0;
  items.value = data.items || [];
  total.value = data.total ?? items.value.length;
  page.value = data.page;
  pages.value = data.pages;
  admin.value = Boolean(data.admin);
}

type FilterKey = "categories" | "topics" | "kinds" | "ratios" | "tags";
const filterRefs: Record<FilterKey, Ref<string[]>> = { categories, topics, kinds, ratios, tags };

function toggle(key: FilterKey, value: string) {
  const list = filterRefs[key].value;
  const index = list.indexOf(value);
  if (index === -1) list.push(value);
  else list.splice(index, 1);
  void reload(1);
}

function clear(key: FilterKey) {
  if (!filterRefs[key].value.length) return;
  filterRefs[key].value = [];
  void reload(1);
}

function resetFilters() {
  categories.value = [];
  topics.value = [];
  kinds.value = [];
  ratios.value = [];
  tags.value = [];
  q.value = "";
  void reload(1);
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
  coverNote.value = "";
  const data = await api<{ calls: number; missing?: number; model?: string; known_yuan?: number }>("/api/templates/covers/estimate");
  coverCalls.value = data.calls ?? data.missing ?? 0;
  coverModel.value = data.model || "";
  coverCost.value = Number(data.known_yuan || 0).toFixed(2);
  coverAsk.value = true;
}

async function generateCovers(limit: number) {
  if (coverBusy.value) return;
  coverBusy.value = true;
  coverNote.value = t("templates.coversGenerating");
  try {
    const data = await api<{ generated?: number; failed?: number; remaining?: number }>("/api/templates/covers/generate", {
      method: "POST",
      body: JSON.stringify({ confirm: true, limit }),
    });
    coverAsk.value = false;
    coverNote.value = t("templates.coversResult", {
      generated: data.generated ?? 0,
      failed: data.failed ?? 0,
      remaining: data.remaining ?? 0,
    });
    await reload(page.value);
  } catch (err) {
    coverNote.value = err instanceof Error ? err.message : t("templates.coversDone");
  } finally {
    coverBusy.value = false;
  }
}

onMounted(async () => {
  await reload(1);
  projects.value = await api("/api/projects");
});
</script>
