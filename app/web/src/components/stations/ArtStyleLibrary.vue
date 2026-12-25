<template>
  <section class="card">
    <h2>画风预设库</h2>
    <p class="muted">千幕原创画风预设：按媒介和标签筛选，一键套用到当前作品的分镜与出图提示词。每套含色板、材质与光影拆解、通用提示词模板、动态建议、负面提示词和本机生成的色板预览图。不拷贝任何外部仓库图片或原文案。</p>
    <div class="row" style="margin-bottom: 8px">
      <select v-model="medium" style="max-width: 160px">
        <option value="">全部媒介</option>
        <option v-for="item in media" :key="item.id" :value="item.id">{{ item.name }}</option>
      </select>
      <select v-model="tag" style="max-width: 140px">
        <option value="">全部标签</option>
        <option v-for="item in allTags" :key="item" :value="item">{{ item }}</option>
      </select>
      <input v-model="query" placeholder="搜索画风名称、材质或提示词" style="max-width: 240px" />
    </div>
    <p v-if="note" class="muted">{{ note }}</p>
    <p v-if="currentStyle" class="muted">当前作品已套用画风：<strong>{{ currentStyle.name }}</strong>（{{ currentStyle.medium_label || currentStyle.medium }}）</p>
    <p v-if="!items.length" class="muted">没有符合条件的画风预设。</p>
    <div class="style-grid">
      <article
        v-for="item in items"
        :key="item.id"
        class="style-card"
        :class="{ picked: currentStyle?.id === item.id }"
      >
        <img v-if="item.preview_url" :src="item.preview_url" :alt="item.name + ' 色板预览'" class="style-preview" />
        <div v-else class="style-preview style-preview-text">{{ item.name }}</div>
        <div class="row" style="justify-content: space-between">
          <strong>{{ item.name }}</strong>
          <span class="muted">{{ item.medium_label }}<span v-if="item.custom"> · 自定义</span></span>
        </div>
        <div class="row" style="gap: 6px; margin: 6px 0">
          <span v-for="key in ['primary', 'secondary', 'accent']" :key="key" class="swatch" :style="{ background: item.palette?.[key] || '#eee' }" :title="item.palette?.[key]" />
          <span v-for="t in item.tags" :key="t" class="status-pill">{{ t }}</span>
        </div>
        <details>
          <summary>结构化说明与提示词</summary>
          <div class="muted">材质与光影：{{ item.material_light }}</div>
          <div class="muted">通用提示词模板：{{ item.prompt_template }}</div>
          <div class="muted">动态建议：{{ item.motion }}</div>
          <div class="muted">负面提示词：{{ item.negative }}</div>
        </details>
        <div class="row" style="margin-top: 8px">
          <button v-if="ws" class="secondary" type="button" :disabled="busy === item.id" @click="apply(item.id)">套用到当前作品</button>
          <button v-if="item.custom" class="secondary" type="button" :disabled="busy === item.id" @click="removeCustom(item.id)">删掉</button>
        </div>
      </article>
    </div>
    <details style="margin-top: 12px">
      <summary>保存一个自定义画风</summary>
      <div class="row">
        <div style="flex: 1; min-width: 150px">
          <label>画风名称</label>
          <input v-model="custom.name" placeholder="例如：暖纸淡彩" />
        </div>
        <div style="min-width: 140px">
          <label>媒介分类</label>
          <select v-model="custom.medium">
            <option v-for="item in media" :key="'c-' + item.id" :value="item.id">{{ item.name }}</option>
          </select>
        </div>
      </div>
      <div class="row">
        <div>
          <label>主色</label>
          <input v-model="custom.primary" placeholder="#d8c3a5" />
        </div>
        <div>
          <label>辅色</label>
          <input v-model="custom.secondary" placeholder="#7a6a58" />
        </div>
        <div>
          <label>点缀色</label>
          <input v-model="custom.accent" placeholder="#c45a3c" />
        </div>
      </div>
      <label>标签（逗号分隔）</label>
      <input v-model="custom.tags" placeholder="手绘，温暖" />
      <label>材质与光影拆解</label>
      <textarea v-model="custom.material_light" rows="2"></textarea>
      <label>通用风格提示词模板（用 {subject} 代表主体）</label>
      <textarea v-model="custom.prompt_template" rows="2" placeholder="例如：…风格，{subject}，纸张颗粒，柔光…"></textarea>
      <label>视频动态建议</label>
      <input v-model="custom.motion" placeholder="例如：缓慢横移 2 秒" />
      <label>负面提示词</label>
      <input v-model="custom.negative" placeholder="例如：文字、水印、画面倾斜" />
      <label>预览图（可不填，千幕会自动生成色板预览）</label>
      <input type="file" accept="image/*" @change="onPreviewFile" />
      <div class="row" style="margin-top: 8px">
        <button type="button" :disabled="savingCustom" @click="saveCustom">{{ savingCustom ? "保存中…" : "保存自定义画风" }}</button>
      </div>
    </details>
  </section>
</template>

<script setup lang="ts">
import { computed, inject, onMounted, reactive, ref } from "vue";
import { api } from "../../api/client";
import { WORKSPACE_KEY } from "../../workspace/context";

type Style = {
  id: string;
  name: string;
  medium: string;
  medium_label?: string;
  tags: string[];
  palette?: Record<string, string>;
  material_light: string;
  prompt_template: string;
  motion: string;
  negative: string;
  preview_url?: string;
  custom?: boolean;
};

const ws = inject(WORKSPACE_KEY, null);
const items = ref<Style[]>([]);
const media = ref<{ id: string; name: string }[]>([]);
const tags = ref<string[]>([]);
const medium = ref("");
const tag = ref("");
const query = ref("");
const note = ref("");
const busy = ref("");
const savingCustom = ref(false);
const previewData = ref("");
const custom = reactive({
  name: "",
  medium: "handdrawn",
  primary: "",
  secondary: "",
  accent: "",
  tags: "",
  material_light: "",
  prompt_template: "",
  motion: "",
  negative: "",
});

const allTags = computed(() => tags.value);
const currentStyle = computed(() => (ws ? ((ws.payload.value.art_style || null) as Style | null) : null));

async function load() {
  const params = new URLSearchParams();
  if (medium.value) params.set("medium", medium.value);
  if (tag.value) params.set("tag", tag.value);
  if (query.value.trim()) params.set("q", query.value.trim());
  const data = await api<{ items: Style[]; media: { id: string; name: string }[]; tags: string[] }>(
    "/api/art-styles" + (params.toString() ? "?" + params.toString() : ""),
  );
  items.value = data.items || [];
  media.value = data.media || [];
  tags.value = data.tags || [];
}

async function apply(styleId: string) {
  if (!ws) {
    note.value = "请进入一部作品的分工作台后再套用画风预设。";
    return;
  }
  busy.value = styleId;
  note.value = "";
  try {
    await ws.applyArtStyle(styleId);
    note.value = "已套用到当前作品的分镜与出图提示词，并写入画风预设.md。";
  } catch (err) {
    note.value = err instanceof Error ? err.message : "画风预设没有套用";
  } finally {
    busy.value = "";
  }
}

async function removeCustom(styleId: string) {
  busy.value = styleId;
  note.value = "";
  try {
    await api(`/api/art-styles/${styleId}`, { method: "DELETE" });
    note.value = "已删除自定义画风。";
    await load();
  } catch (err) {
    note.value = err instanceof Error ? err.message : "自定义画风没有删除";
  } finally {
    busy.value = "";
  }
}

function onPreviewFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    previewData.value = String(reader.result || "");
  };
  reader.readAsDataURL(file);
}

async function saveCustom() {
  savingCustom.value = true;
  note.value = "";
  try {
    await api("/api/art-styles", {
      method: "POST",
      body: JSON.stringify({
        name: custom.name,
        medium: custom.medium,
        tags: custom.tags.split(/[,，、]/).map((item) => item.trim()).filter(Boolean),
        palette: { primary: custom.primary, secondary: custom.secondary, accent: custom.accent },
        material_light: custom.material_light,
        prompt_template: custom.prompt_template,
        motion: custom.motion,
        negative: custom.negative,
        preview_data: previewData.value,
      }),
    });
    note.value = "自定义画风已保存。";
    custom.name = "";
    custom.tags = "";
    custom.material_light = "";
    custom.prompt_template = "";
    custom.motion = "";
    custom.negative = "";
    previewData.value = "";
    await load();
  } catch (err) {
    note.value = err instanceof Error ? err.message : "自定义画风没有保存";
  } finally {
    savingCustom.value = false;
  }
}

onMounted(() => {
  void load();
});
</script>
