<template>
  <main class="page">
    <section class="card">
      <h1>{{ t("create.title") }}</h1>
      <p>{{ t("create.step") }}</p>
      <label>{{ t("create.kind") }}</label>
      <select v-model="typeId" @change="onTypeChange">
        <option v-for="item in types" :key="item.id" :value="item.id">{{ kindName(item.id, item.name) }}</option>
      </select>
      <p class="muted">{{ t("create.subtypeHint", { list: (current?.children || []).map(childName).join("、") }) }}</p>
      <label>{{ t("create.subtype") }}</label>
      <select v-model="subtype">
        <option v-for="item in current?.children || []" :key="item" :value="item">{{ childName(item) }}</option>
      </select>
      <p v-if="!canEnter" class="muted">{{ t("create.later") }}</p>
      <label>{{ t("create.name") }}</label>
      <input v-model="name" :placeholder="t('create.namePh')" />
      <label>输入方式</label>
      <select v-model="inputMode">
        <option value="idea">写一个想法</option>
        <option value="novel">导入小说（.txt / .md / .docx，长篇小说分章读取）</option>
        <option value="script">导入现成剧本或文案</option>
        <option v-if="typeId === 'promo'" value="brief">从客户简报开始</option>
      </select>
      <p v-if="inputMode === 'script'" class="muted">导入的稿没确认前，后面不能正式生成。系统可以按你的要求改这一份稿，不丢掉重写成另一套。</p>

      <div v-if="inputMode === 'idea'">
        <label>{{ t("create.idea") }}</label>
        <textarea v-model="idea" rows="6" :placeholder="t('create.ideaPh')"></textarea>
      </div>

      <div v-if="inputMode === 'novel'">
        <label>导入小说文件</label>
        <input type="file" accept=".txt,.md,.docx" @change="onTextFile" />
        <p class="muted">{{ fileNote }}</p>
        <div v-if="chapters.length">
          <p class="muted">已按章节切分：共 {{ chapters.length }} 章，点选一章读取。</p>
          <div class="row" style="max-height: 180px; overflow: auto">
            <button
              v-for="item in chapters"
              :key="'ch-' + item.index"
              type="button"
              :class="item.index === chapterIndex ? '' : 'secondary'"
              @click="pickChapter(item.index)"
            >
              {{ item.title }}（{{ item.chars }} 字）
            </button>
          </div>
        </div>
        <label>{{ t("create.novel") }}</label>
        <textarea v-model="novel" rows="4" :placeholder="t('create.novelPh')"></textarea>
      </div>

      <div v-if="inputMode === 'script'">
        <label>导入现成剧本或文案（可直接上传，也可粘贴）</label>
        <input type="file" accept=".txt,.md,.docx" @change="onTextFile" />
        <p class="muted">{{ fileNote }}</p>
        <textarea v-model="importedScript" rows="8" placeholder="粘贴现成剧本或文案，或上传 .txt / .md / .docx"></textarea>
      </div>

      <div v-if="inputMode === 'brief'">
        <label>客户简报（产品、约束、必须出现和不能出现的表述）</label>
        <input type="file" accept=".txt,.md,.docx" @change="onTextFile" />
        <p class="muted">{{ fileNote }}</p>
        <textarea v-model="clientBrief" rows="6" placeholder="粘贴或上传客户简报"></textarea>
        <label>补充想法（可不填）</label>
        <textarea v-model="idea" rows="2"></textarea>
      </div>

      <template v-if="typeId === 'drama' && subtype === '电影'">
        <label>场次数（不填默认 1 场；电影按场次推进，全部确认后先合成整片）</label>
        <input v-model="scenes" type="number" min="1" max="60" placeholder="默认 1" />
      </template>
      <template v-if="(typeId === 'drama' && subtype !== '电影') || typeId === 'anime'">
        <label>集数（不填默认 1 集；按集推进，先完成当前一集再进入下一集）</label>
        <input v-model="episodes" type="number" min="1" max="60" placeholder="默认 1" />
      </template>
      <template v-if="typeId === 'graphic'">
        <label>{{ subtype === "连环画" ? "页数（不填默认 1 页；按页推进）" : "张数（不填默认 1 张）" }}</label>
        <input v-model="pages" type="number" min="1" max="60" placeholder="默认 1" />
        <h3>印刷尺寸和出血（可不填）</h3>
        <p class="muted">要印刷成册时填写，单位毫米。没填写时不导出印刷 PDF，也不编造毫米数。</p>
        <div class="row">
          <div>
            <label>宽（毫米）</label>
            <input v-model="printWidth" type="number" min="0.1" step="0.1" placeholder="可不填" />
          </div>
          <div>
            <label>高（毫米）</label>
            <input v-model="printHeight" type="number" min="0.1" step="0.1" placeholder="可不填" />
          </div>
          <div>
            <label>出血（毫米）</label>
            <input v-model="printBleed" type="number" min="0" step="0.1" placeholder="可不填" />
          </div>
        </div>
      </template>
      <template v-if="typeId === 'drama' || typeId === 'anime'">
        <h3>品牌植入（可不填）</h3>
        <p class="muted">不填写就不植入。植入不破坏人物动机和情节，同一场只放一处主要露出，剧情作品默认不接品牌片尾和行动号召。</p>
        <label class="row">
          <input v-model="placement.enabled" type="checkbox" style="width: auto" />
          要安排品牌植入
        </label>
        <div v-if="placement.enabled">
          <label>品牌名</label>
          <input v-model="placement.brand" placeholder="例如：某某茶业" />
          <label>产品或服务</label>
          <input v-model="placement.product" placeholder="例如：湖畔清茶" />
          <label>允许露出的方式</label>
          <input v-model="placement.allowed" placeholder="例如：只在道具和一句剧情对白里出现" />
          <label>必须出现的名称或原句</label>
          <input v-model="placement.required_text" placeholder="可不填" />
          <label>不能出现的表述或画面</label>
          <input v-model="placement.forbidden" placeholder="例如：不能念卖点、不能出现功效承诺" />
          <label>希望落在哪一场或哪一集</label>
          <input v-model="placement.target" placeholder="例如：第 2 场 / 第 1 集" />
          <label>备注</label>
          <input v-model="placement.note" placeholder="可不填" />
        </div>
      </template>
      <label>{{ t("create.duration") }}</label>
      <input v-model="duration" type="number" min="6" max="180" :placeholder="t('create.durationPh')" />
      <p class="muted">{{ t("create.defaults") }}</p>
      <label>{{ t("create.aspect") }}</label>
      <select v-model="aspect">
        <option v-for="item in aspectOptions" :key="item" :value="item">{{ item }}</option>
      </select>
      <label>{{ t("create.director") }}</label>
      <select v-model="directorPreset">
        <option value="">{{ t("create.directorNone") }}</option>
        <option v-for="item in directors" :key="item.id" :value="item.id">{{ item.nameZh }}</option>
      </select>
      <p class="muted">{{ t("create.directorHint") }}</p>
      <label>{{ t("create.borrow") }}</label>
      <select v-model="directorBorrow">
        <option value="">{{ t("create.directorNone") }}</option>
        <option v-for="item in directors" :key="'b-' + item.id" :value="item.id">{{ item.nameZh }}</option>
      </select>
      <label>{{ t("create.borrowDim") }}</label>
      <select v-model="borrowDim">
        <option value="">{{ t("create.directorNone") }}</option>
        <option v-for="item in dims" :key="item" :value="item">{{ item }}</option>
      </select>
      <label>{{ t("create.light") }}</label>
      <select v-model="lightPreset">
        <option value="">{{ t("create.baseline") }}</option>
        <option v-for="item in lights" :key="item.id" :value="item.id">{{ item.nameZh }}</option>
      </select>
      <label>{{ t("create.aesthetic") }}</label>
      <select v-model="aestheticPreset">
        <option value="">{{ t("create.baseline") }}</option>
        <option v-for="item in aesthetics" :key="item.id" :value="item.id">{{ item.nameZh }}</option>
      </select>
      <label v-if="typeId === 'social'" class="row">
        <input v-model="keepSingle" type="checkbox" />
        {{ t("create.keepSingle") }}
      </label>
      <div class="row" style="margin-top: 10px">
        <button class="secondary" @click="router.push('/templates')">{{ t("create.fromTemplate") }}</button>
      </div>
      <p v-if="error" class="muted">{{ error }}</p>
      <div class="row">
        <button @click="submit" :disabled="!canEnter || busy">{{ busy ? t("create.submitting") : t("create.submit") }}</button>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../api/client";
import { childName, kindName, t } from "../i18n";

type TypeItem = { id: string; name: string; children: string[]; phase1: boolean };

const route = useRoute();
const router = useRouter();
const types = ref<TypeItem[]>([]);
const typeId = ref((route.query.kind as string) || "promo");
const subtype = ref("");
const name = ref("");
const idea = ref("");
const novel = ref("");
const duration = ref("");
const aspect = ref("16:9");
const keepSingle = ref(false);
const directorPreset = ref("");
const directorBorrow = ref("");
const borrowDim = ref("");
const lightPreset = ref("");
const aestheticPreset = ref("");
const directors = ref<{ id: string; nameZh: string }[]>([]);
const lights = ref<{ id: string; nameZh: string }[]>([]);
const aesthetics = ref<{ id: string; nameZh: string }[]>([]);
const dims = ref<string[]>([]);
const error = ref("");
const busy = ref(false);
const inputMode = ref("idea");
const importedScript = ref("");
const clientBrief = ref("");
const chapters = ref<{ index: number; title: string; text: string; chars: number }[]>([]);
const chapterIndex = ref(0);
const fileNote = ref("");
const scenes = ref("");
const episodes = ref("");
const pages = ref("");
const printWidth = ref("");
const printHeight = ref("");
const printBleed = ref("");
const placement = ref({
  enabled: false,
  brand: "",
  product: "",
  allowed: "",
  required_text: "",
  forbidden: "",
  target: "",
  note: "",
});

const current = computed(() => types.value.find((item) => item.id === typeId.value));
const canEnter = computed(() => {
  if (typeId.value === "promo" || typeId.value === "graphic" || typeId.value === "social" || typeId.value === "anime") return true;
  if (typeId.value === "drama") return true;
  if (typeId.value === "three") return true;
  return false;
});
const aspectOptions = computed(() => (typeId.value === "social" ? ["9:16", "16:9", "4:3", "1:1", "3:4"] : ["16:9", "9:16"]));
const styleByKind: Record<string, string> = {
  drama: "写实剧情",
  graphic: "平面构图",
  social: "社交短片",
  anime: "动画动漫",
  three: "立体展示",
  promo: "商业文字动效",
};

function defaultAspect(kind: string) {
  return kind === "drama" || kind === "social" ? "9:16" : "16:9";
}

function onTypeChange() {
  subtype.value = current.value?.children[0] || "";
  aspect.value = defaultAspect(typeId.value);
  if (inputMode.value === "brief" && typeId.value !== "promo") inputMode.value = "idea";
}

function pickChapter(index: number) {
  chapterIndex.value = index;
  novel.value = chapters.value[index]?.text || "";
}

async function onTextFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  fileNote.value = "正在读取 " + file.name + "…";
  const body = new FormData();
  body.append("file", file);
  try {
    const res = await fetch("/api/intake/extract", { method: "POST", body });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(String(data.detail || "文件读不出来"));
    const text = String(data.chapters?.[0]?.text || data.preview || "");
    if (inputMode.value === "novel") {
      chapters.value = data.chapters || [];
      pickChapter(0);
      fileNote.value = `已读取 ${data.filename}：${data.chars} 字，共 ${data.chapter_count} 章。`;
    } else if (inputMode.value === "brief") {
      clientBrief.value = data.preview || text;
      fileNote.value = `已读取 ${data.filename}：${data.chars} 字（如较长请确认内容完整后再补充粘贴）。`;
    } else {
      importedScript.value = text;
      fileNote.value = `已读取 ${data.filename}：${data.chars} 字，确认前不会正式生成。`;
    }
  } catch (err) {
    fileNote.value = err instanceof Error ? err.message : "文件读不出来";
  } finally {
    input.value = "";
  }
}

onMounted(async () => {
  const data = await api<{ types: TypeItem[] }>("/api/types");
  types.value = data.types;
  if (!types.value.some((item) => item.id === typeId.value)) typeId.value = "promo";
  subtype.value = current.value?.children.includes("微短剧") && typeId.value === "drama"
    ? "微短剧"
    : current.value?.children[0] || "";
  aspect.value = defaultAspect(typeId.value);
  const presets = await api<{
    directors: { id: string; nameZh: string }[];
    lights: { id: string; nameZh: string }[];
    aesthetics: { id: string; nameZh: string }[];
    dims: string[];
  }>("/api/presets");
  directors.value = presets.directors || [];
  lights.value = presets.lights || [];
  aesthetics.value = presets.aesthetics || [];
  dims.value = presets.dims || [];
});

async function submit() {
  error.value = "";
  busy.value = true;
  try {
    if (inputMode.value === "script" && !importedScript.value.trim()) {
      throw new Error("请先导入或粘贴现成剧本、文案");
    }
    if (inputMode.value === "brief" && !clientBrief.value.trim()) {
      throw new Error("请先填写或上传客户简报");
    }
    const printSpec: Record<string, number | null> = {};
    if (typeId.value === "graphic") {
      if (printWidth.value !== "") printSpec.width_mm = Number(printWidth.value);
      if (printHeight.value !== "") printSpec.height_mm = Number(printHeight.value);
      if (printBleed.value !== "") printSpec.bleed_mm = Number(printBleed.value);
      if ((printSpec.width_mm == null) !== (printSpec.height_mm == null)) {
        throw new Error("印刷尺寸的宽和高要一起填写");
      }
    }
    const placementBody =
      (typeId.value === "drama" || typeId.value === "anime") && placement.value.enabled && placement.value.brand.trim()
        ? placement.value
        : undefined;
    const created = await api<{ id: string }>("/api/projects", {
      method: "POST",
      body: JSON.stringify({
        name: name.value,
        kind: typeId.value,
        subtype: subtype.value,
        idea: idea.value,
        novel: novel.value,
        duration: duration.value ? Number(duration.value) : null,
        aspect: aspect.value,
        style: styleByKind[typeId.value] || "商业文字动效",
        keep_single_take: keepSingle.value,
        director_preset: directorPreset.value,
        director_borrow: directorBorrow.value,
        director_borrow_dims: borrowDim.value ? [borrowDim.value] : [],
        light_preset: lightPreset.value,
        aesthetic_preset: aestheticPreset.value,
        input_mode: inputMode.value,
        imported_script: inputMode.value === "script" ? importedScript.value : "",
        client_brief: inputMode.value === "brief" ? clientBrief.value : "",
        scenes: typeId.value === "drama" && subtype.value === "电影" && scenes.value ? Number(scenes.value) : null,
        episodes: episodes.value ? Number(episodes.value) : null,
        pages: typeId.value === "graphic" && pages.value ? Number(pages.value) : null,
        brand_placement: placementBody || null,
        print_spec: Object.keys(printSpec).length ? printSpec : null,
        novel_name: inputMode.value === "novel" ? fileNote.value : "",
      }),
    });
    if (inputMode.value === "novel" && chapters.value.length) {
      await api(`/api/projects/${created.id}/intake`, {
        method: "POST",
        body: JSON.stringify({
          input_mode: "novel",
          novel_name: fileNote.value,
          chapters: chapters.value,
          novel_chapter_index: chapterIndex.value,
        }),
      });
    }
    await api(`/api/projects/${created.id}/write`, { method: "POST" });
    const mode = String(route.query.mode || "");
    const flowId = String(route.query.flow || "");
    if (mode === "oneclick") {
      await api(`/api/projects/${created.id}/one-click`, { method: "POST" });
      router.push(`/project/${created.id}/studio/home`);
      return;
    }
    if (mode === "custom") {
      await api(`/api/projects/${created.id}/custom-combo`, {
        method: "POST",
        body: JSON.stringify({ mode: "custom", enabled: [], flow_id: flowId }),
      });
      router.push(`/project/${created.id}/studio/capabilities`);
      return;
    }
    router.push(`/project/${created.id}/studio/home`);
  } catch (err) {
    error.value = err instanceof Error ? err.message : t("create.fail");
  } finally {
    busy.value = false;
  }
}
</script>
