<template>
  <section class="card">
    <h2>导出</h2>
    <p v-if="!ws.payload.value.film_confirmed" class="muted">确认成片后才能导出。</p>
    <div v-if="ws.payload.value.film_confirmed">
      <label>水印文字</label>
      <input v-model="ws.watermark.value" placeholder="给样片加上的水印" />
      <label class="row" style="margin-top: 10px">
        <input v-model="ws.exportJianying.value" type="checkbox" />
        {{ t("project.jianyingAlso") }}
      </label>
      <p class="muted">{{ t("project.jianyingHint") }}</p>
      <div class="row" style="margin-top: 10px">
        <button @click="ws.exportSample">导出样片</button>
        <button class="secondary" @click="ws.exportFilm">导出成片</button>
      </div>
      <video v-if="ws.files.value.sample" :src="ws.files.value.sample" controls></video>
      <video v-if="ws.files.value.export" :src="ws.files.value.export" controls></video>
      <p class="muted" v-if="ws.payload.value.watermark_reason">{{ ws.payload.value.watermark_reason }}</p>
      <p v-if="ws.payload.value.sample_file">样片：{{ ws.payload.value.sample_file }}</p>
      <p v-if="ws.payload.value.export_file">成片：{{ ws.payload.value.export_file }}</p>
      <h3>{{ t("project.jianyingTitle") }}</h3>
      <p class="muted">{{ t("project.jianyingOptional") }}</p>
      <p class="muted">{{ t("project.jianyingWatermark") }}</p>
      <p class="muted" v-if="ws.jianyingStatus.value.note">{{ ws.jianyingStatus.value.note }}</p>
      <p class="muted" v-if="ws.jianyingStatus.value.version">{{ t("project.jianyingVersion") }}{{ ws.jianyingStatus.value.version }}</p>
      <div class="row">
        <button class="secondary" @click="ws.exportJianyingDraft" :disabled="ws.busy.value">{{ t("project.jianyingExport") }}</button>
        <button class="secondary" @click="ws.installJianyingDraft" :disabled="ws.busy.value || !ws.payload.value.jianying_draft">{{ t("project.jianyingInstall") }}</button>
      </div>
      <p v-if="ws.payload.value.jianying_draft?.dir">{{ t("project.jianyingDir") }}{{ ws.payload.value.jianying_draft.dir }}</p>
      <p class="muted" v-if="ws.payload.value.jianying_note">{{ ws.payload.value.jianying_note }}</p>
      <p class="muted" v-if="ws.payload.value.jianying_install_note">{{ ws.payload.value.jianying_install_note }}</p>
      <p class="muted" v-if="ws.payload.value.jianying_error">{{ ws.payload.value.jianying_error }}</p>
      <p v-if="ws.files.value.jianying_note">{{ t("project.jianyingNoteFile") }}{{ ws.files.value.jianying_note }}</p>
      <h3>选定封面</h3>
      <label>封面时间（秒）</label>
      <input v-model.number="ws.coverTime.value" type="number" step="any" min="0" />
      <label>封面文字，不填就用确认文案</label>
      <input v-model="ws.coverTitle.value" />
      <button class="secondary" @click="ws.pickCover" :disabled="ws.busy.value">从成片选定封面</button>
      <img v-if="ws.files.value.cover" :src="ws.files.value.cover" alt="封面" style="max-width: 240px; margin-top: 10px" />
      <h3>交付文件</h3>
      <p class="muted">确认成片后，可以另外导出无字幕母带、分轨、单独字幕和封面。</p>
      <div class="row">
        <button class="secondary" @click="ws.exportDeliver({ master: true })">导出无字幕母带</button>
        <button class="secondary" @click="ws.exportDeliver({ stems: true })">导出分轨</button>
        <button class="secondary" @click="ws.exportDeliver({ captions: true })">导出单独字幕</button>
        <button class="secondary" @click="ws.exportDeliver({ cover: true })">导出封面</button>
      </div>
      <p v-if="ws.files.value.master">无字幕母带：{{ ws.files.value.master }}</p>
      <p v-if="ws.files.value.voice_stem">旁白分轨：{{ ws.files.value.voice_stem }}</p>
      <p v-if="ws.files.value.picture_stem">画面分轨：{{ ws.files.value.picture_stem }}</p>
      <p v-if="ws.files.value.captions">单独字幕：{{ ws.files.value.captions }}</p>
      <p v-if="ws.files.value.cover_export">封面：{{ ws.files.value.cover_export }}</p>
      <h3>多平台规格与审片页</h3>
      <p class="muted">确认成片后，可以按平台导出多种规格，并生成一个本机审片页，带成片、修改意见和交付规格。不代替成片确认。</p>
      <div class="row" style="margin-bottom: 8px">
        <label v-for="item in platforms" :key="item" class="row" style="margin: 0; width: auto">
          <input type="checkbox" style="width: auto" :checked="platformPicked.includes(item)" @change="togglePlatform(item)" />
          <span>{{ item }}</span>
        </label>
      </div>
      <div class="row">
        <button class="secondary" type="button" :disabled="platformBusy || !platformPicked.length" @click="doExportPlatforms">
          {{ platformBusy ? "导出中…" : "导出多平台规格和审片页" }}
        </button>
      </div>
      <p v-if="platformNote" class="muted">{{ platformNote }}</p>
      <div v-if="platformExports.length">
        <div v-for="item in platformExports" :key="item.ratio" class="muted">{{ item.ratio }} · {{ item.width }}×{{ item.height }} · {{ item.file }}</div>
      </div>
      <p v-if="ws.payload.value.review_page" class="muted">审片页：<a :href="reviewPageUrl" target="_blank">{{ ws.payload.value.review_page }}</a></p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api } from "../../api/client";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const platforms = ref<string[]>(["16:9", "9:16", "1:1", "4:3", "3:4"]);
const platformPicked = ref<string[]>([]);
const platformBusy = ref(false);
const platformNote = ref("");

const platformExports = computed<{ ratio: string; width: number; height: number; file: string }[]>(() => {
  const data = (ws.payload.value.platform_exports || {}) as Record<string, any>;
  return Object.entries(data).map(([ratio, info]) => {
    const row = (info || {}) as Record<string, any>;
    return { ratio, width: Number(row.width || 0), height: Number(row.height || 0), file: String(row.file || "") };
  });
});
const reviewPageUrl = computed(() => {
  const rel = String(ws.payload.value.review_page || "");
  if (!rel) return "";
  const match = rel.match(/^outputs\/(.+)$/);
  if (!match) return rel;
  return `/media/${match[1]}`;
});

function togglePlatform(value: string) {
  platformPicked.value = platformPicked.value.includes(value)
    ? platformPicked.value.filter((item) => item !== value)
    : [...platformPicked.value, value];
}

async function doExportPlatforms() {
  platformBusy.value = true;
  platformNote.value = "";
  try {
    await ws.exportPlatforms(platformPicked.value);
    platformNote.value = "多平台规格和审片页已导出。";
    await ws.load(true);
  } catch (err) {
    platformNote.value = err instanceof Error ? err.message : "多平台规格没有导出";
  } finally {
    platformBusy.value = false;
  }
}

onMounted(async () => {
  try {
    const options = await api<{ platforms: string[] }>("/api/workspace/options");
    if (options.platforms?.length) platforms.value = options.platforms;
  } catch {
    /* 使用默认规格 */
  }
  platformPicked.value = [...(ws.payload.value.platform_wanted || [])];
  if (!platformPicked.value.length) platformPicked.value = [...platforms.value];
});
</script>
