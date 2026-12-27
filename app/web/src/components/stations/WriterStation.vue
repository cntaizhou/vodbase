<template>
  <div>
    <section class="card" v-if="units?.enabled && units.items.length">
      <h2>{{ t("writer.unitsTitle", { type: units.unit_type || t("writer.unitDefault") }) }}</h2>
      <p class="muted">
        {{ t("writer.unitHint", { type: units.unit_type || t("writer.unitDefault") }) }}
        <span v-if="units.mode === 'compose'">{{ units.whole_source || t("writer.composeHint") }}</span>
        <span v-else>{{ t("writer.episodeHint", { type: units.unit_type || t("writer.unitDefault") }) }}</span>
      </p>
      <div class="row" style="margin-bottom: 8px">
        <span v-for="item in units.items" :key="item.id" class="status-pill" :class="item.index === units.index ? 'ok' : ''">
          {{ item.label }} · {{ item.status }}
        </span>
      </div>
      <div class="row">
        <span v-if="units.items[units.index]">{{ t("writer.current") }}: {{ units.items[units.index].label }} · {{ units.items[units.index].status }}
          <span v-if="units.items[units.index].error" class="muted"> · {{ units.items[units.index].error }}</span>
        </span>
        <t-button theme="default" variant="outline" type="button" :disabled="ws.busy.value || units.index <= 0" @click="ws.prevUnit()">{{ t("writer.prevUnit", { type: units.unit_type || t("writer.unitDefault") }) }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="ws.busy.value || units.index>= units.items.length - 1" @click="ws.nextUnit()">{{ t("writer.nextUnit", { type: units.unit_type || t("writer.unitDefault") }) }}</t-button>
        <template v-if="units.mode === 'episode' && units.items[units.index]?.film_confirmed">
          <t-button theme="primary" variant="base" type="button" :disabled="ws.busy.value || units.index>= units.items.length - 1"
            @click="ws.nextUnit()"
          >
            {{ t("writer.nextConfirmed", { type: units.unit_type || t("writer.unitDefault") }) }}
          </t-button>
        </template>
      </div>
      <p v-if="units.whole_composed" class="muted">{{ t("writer.wholeComposed", { type: units.unit_type || t("writer.unitDefault") }) }}</p>
      <div class="row" style="margin-top: 8px">
        <label class="row" style="margin: 0; width: auto">
          <span class="muted">{{ t("writer.unitCount", { type: units.unit_type || t("writer.unitDefault") }) }}</span>
          <t-input-number v-model="unitCount" min="1" max="60" theme="normal" style="width: 110px" />
        </label>
        <t-button theme="default" variant="outline" type="button" :disabled="ws.busy.value" @click="ws.updateUnitCount(unitCount)">{{ t("writer.saveCount") }}</t-button>
        <t-button theme="default" variant="outline" type="button" :disabled="ws.busy.value" @click="ws.planUnitRoutes()">{{ t("writer.planRoutes") }}</t-button>
      </div>
      <div v-if="unitRoutes.length" style="margin-top: 8px">
        <div v-for="unit in unitRoutes" :key="'ur-' + unit.unit_id" class="muted">
          {{ unit.label }}：{{ unit.shots.length }} 个镜头，路线
          <span v-if="!unit.shots.length">待写稿后自动选择</span>
          <span v-else>{{ Array.from(new Set(unit.shots.map((s: any) => s.route))).join("、") }}</span>
        </div>
      </div>
    </section>
    <section class="card">
      <t-radio-group v-model="tab" variant="default-filled" style="margin-bottom: 10px">
        <t-radio-button v-for="item in tabs" :key="item.id" :value="item.id">{{ item.name }}</t-radio-button>
      </t-radio-group>

      <div v-if="tab === 'idea'">
        <h2>{{ t("writer.ideaTitle") }}</h2>
        <p class="muted">{{ t("writer.ideaHint") }}</p>
        <label>{{ t("create.idea") }}</label>
        <pre class="plain">{{ ws.payload.value.idea || t("writer.ideaEmpty") }}</pre>
        <label>{{ t("writer.novelLabel") }}</label>
        <pre class="plain">{{ ws.payload.value.novel || t("writer.novelEmpty") }}</pre>
        <div v-if="(ws.payload.value.novel_chapters || []).length" style="margin-top: 10px">
          <h3>{{ t("writer.chapters") }}</h3>
          <div class="row">
            <t-button
              v-for="item in ws.payload.value.novel_chapters"
              :key="'wc-' + item.index"
              size="small"
              :theme="item.index === ws.payload.value.novel_chapter_index ? 'primary' : 'default'"
              :variant="item.index === ws.payload.value.novel_chapter_index ? 'base' : 'outline'"
              @click="ws.loadChapter(item.index)"
            >
              {{ item.title }} ({{ t("writer.chars", { n: item.chars }) }})
            </t-button>
          </div>
        </div>
        <div style="margin-top: 12px">
          <h3>{{ t("writer.analysis") }}</h3>
          <p class="muted">{{ t("writer.analysisHint") }}</p>
          <div class="row">
            <t-input v-model="rangeText" :placeholder="t('writer.rangePh')" style="max-width: 280px" />
            <t-button theme="default" variant="outline" type="button" :disabled="analyzing" @click="runAnalysis">{{ analyzing ? t("common.loading") : t("writer.analyze") }}</t-button>
          </div>
          <p v-if="analysisNote" class="muted">{{ analysisNote }}</p>
          <div v-if="analysis" style="margin-top: 8px">
            <p v-if="analysis.coverage" class="banner">
              逐章分析进度：{{ analysis.coverage.analyzed_chapters }}/{{ analysis.coverage.total_chapters }} 章；{{ analysis.coverage.note }}
            </p>
            <p class="muted">适合先改编的范围：{{ analysis.suggested_chapters || "待指定" }}<span v-if="analysis.suggested_reason">（{{ analysis.suggested_reason }}）</span></p>
            <p class="muted">摘要：{{ analysis.summary || "无" }}</p>
            <p v-if="analysis.fallback" class="muted">{{ analysis.fallback }}</p>
            <details v-if="(analysis.chapters || []).length" style="margin-bottom: 8px">
              <summary>{{ t("writer.analysisDetail") }}</summary>
              <div v-for="ch in analysis.chapters" :key="'ch-' + ch.index" class="muted">
                {{ ch.title }} · {{ ch.status }} · {{ ch.chars || 0 }} 字<template v-if="ch.chunks"> · {{ ch.chunks }} 段</template>
                <span v-if="ch.error"> · {{ ch.error }}</span>
              </div>
            </details>
            <div v-for="(group, gIndex) in analysisGroups" :key="'ag-' + gIndex" class="cue-row">
              <strong>{{ group.title }}</strong>
              <div v-if="!group.rows.length" class="muted">暂无</div>
              <div v-for="(row, rIndex) in group.rows" :key="'ar-' + gIndex + '-' + rIndex" class="muted">{{ row }}</div>
            </div>
          </div>
        </div>
      </div>

      <div v-else-if="tab === 'structure'">
        <h2>{{ t("writer.structureTitle") }}</h2>
        <p class="muted">{{ t("writer.structureHint") }}</p>
        <pre class="plain">{{ ws.payload.value.plan || "还没有写出结构。可以回到主工作台用陈景天或一键生成先写策划。" }}</pre>
        <h3>{{ t("writer.skills") }}</h3>
        <p class="muted" style="font-size: 12px; margin-top: 0">{{ t("writer.skillsHint") }}</p>
        <p v-if="!skills.length" class="muted">{{ t("writer.skillsEmpty") }}</p>
        <div v-else class="skill-pick-grid">
          <label
            v-for="item in skills"
            :key="item.id"
            class="skill-pick"
            :class="{ picked: pickedSkills.includes(item.id) }"
            :title="item.id"
          >
            <t-checkbox :checked="pickedSkills.includes(item.id)" @change="toggleSkill(item.id)" />
            <span class="skill-pick-main">
              <span class="skill-pick-title">
                <strong>{{ item.name }}</strong>
                <code>{{ item.short_id || item.id }}</code>
                <span v-if="item.group" class="muted skill-pick-group">{{ item.group }}</span>
              </span>
              <span class="muted skill-pick-desc">{{ item.can }}</span>
            </span>
          </label>
        </div>
        <label>{{ t("writer.templates") }}</label>
        <t-input v-model="templatesText" :placeholder="t('writer.templatesPh')" />
        <div class="row" style="margin-top: 10px">
          <t-button theme="primary" variant="base" type="button" :disabled="saving" @click="saveSkills">{{ saving ? t("common.saving") : t("writer.saveMethod") }}</t-button>
        </div>
        <p v-if="skillNote" class="muted">{{ skillNote }}</p>
      </div>

      <div v-else-if="tab === 'script'">
        <h2>{{ scriptHeading }}</h2>
        <t-button theme="default" variant="outline" @click="ws.saveAsTemplate" :disabled="ws.busy.value">{{ t("project.saveTemplate") }}</t-button>
        <p v-if="!ws.payload.value.script_confirmed && ws.payload.value.script" class="muted">{{ ws.scriptConfirmHint.value }}</p>
        <p v-if="ws.payload.value.input_mode === 'script'" class="muted">{{ t("writer.importedHint") }}</p>
        <p v-if="ws.payload.value.input_mode === 'novel' && ws.payload.value.novel_chapter_title" class="muted">当前读取的小说章节：{{ ws.payload.value.novel_chapter_title }}</p>
        <t-textarea v-model="ws.script.value" :autosize="{ minRows: 14 }" @input="ws.dirty.value = true" />
        <div v-if="placementSummary.length" class="banner" style="margin-top: 8px">
          <strong>{{ t("writer.placementList") }}</strong>
          <div v-for="(note, index) in placementSummary" :key="'pl-' + index" class="muted">{{ note }}</div>
        </div>
        <div v-if="(ws.payload.value.placement_confirmation || []).length" class="banner">
          <strong>{{ t("writer.placementCheck") }}</strong>
          <div v-for="(note, index) in ws.payload.value.placement_confirmation" :key="'pc-' + index" class="muted">{{ note }}</div>
        </div>
        <p v-if="ws.payload.value.spoken_seconds" class="muted">旁白和口播按真实配音对照：{{ ws.payload.value.spoken_seconds }} 秒。目标时长 {{ ws.payload.value.duration }} 秒。系统不编造语速。</p>
        <div class="row" style="margin-top: 10px">
          <t-button theme="default" variant="outline" @click="ws.saveScript">{{ t("writer.saveScript") }}</t-button>
          <t-button theme="default" variant="outline" @click="ws.revert">{{ t("writer.revert") }}</t-button>
          <t-button theme="primary" variant="base" class="confirm-pop" @click="ws.confirmScript" :disabled="ws.payload.value.script_confirmed || !ws.script.value.trim() || ws.busy.value">{{ confirmScriptLabel }}</t-button>
        </div>
      </div>

      <div v-else>
        <h2>{{ t("assets.visualTitle") }}</h2>
        <p class="muted">{{ t("writer.visualHint") }}</p>
        <pre class="plain">{{ ws.payload.value.visual_bible || t("writer.visualEmpty") }}</pre>
        <div class="row" style="margin-top: 10px">
          <t-button theme="default" variant="outline" type="button" @click="$emit('open', 'assets')">{{ t("writer.goAssets") }}</t-button>
          <t-button theme="default" variant="outline" type="button" @click="$emit('open', 'director')">{{ t("writer.goDirector") }}</t-button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { api } from "../../api/client";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

defineEmits<{ open: [station: string] }>();

const ws = useWorkspace();
const units = computed(() => ws.workspace.value?.units);
const unitRoutes = computed(() => ((ws.workspace.value?.units as any)?.routes || []) as any[]);
const unitCount = ref(1);
watch(
  () => [units.value?.count, units.value?.unit_type],
  () => {
    if (units.value?.count) unitCount.value = units.value.count;
  },
  { immediate: true },
);
const analyzing = ref(false);
const rangeText = ref("");
const analysisNote = ref("");
const analysis = computed(() => (ws.payload.value.novel_analysis || null) as Record<string, any> | null);
const analysisGroups = computed(() => {
  const data = analysis.value;
  if (!data) return [];
  const showRow = (item: Record<string, any>, key: string, fields: [string, string][]) => {
    const label = String(item[key] || item[fields[0][0]] || "");
    const rest = fields
      .filter(([name]) => name !== key && item[name])
      .map(([name, title]) => `${title}：${item[name]}`)
      .join("；");
    return label + (rest ? `（${rest}）` : "");
  };
  return [
    { title: "人物", rows: (data.characters || []).map((item: any) => showRow(item, "name", [["desc", "简介"], ["chapters", "章节"]])) },
    { title: "人物关系", rows: (data.relationships || []).map((item: any) => showRow(item, "pair", [["relation", "关系"], ["note", "说明"]])) },
    { title: "情节线", rows: (data.plot_lines || []).map((item: any) => showRow(item, "name", [["desc", "说明"]])) },
    { title: "场景", rows: (data.scenes || []).map((item: any) => showRow(item, "name", [["desc", "说明"], ["chapters", "章节"]])) },
    { title: "关键事件", rows: (data.key_events || []).map((item: any) => showRow(item, "event", [["chapters", "章节"]])) },
  ];
});

async function runAnalysis() {
  analyzing.value = true;
  analysisNote.value = "";
  try {
    await ws.analyzeNovel(rangeText.value.trim());
    analysisNote.value = "小说分析已更新。";
  } catch (err) {
    analysisNote.value = err instanceof Error ? err.message : "小说没有分析完成";
  } finally {
    analyzing.value = false;
  }
}

const placementSummary = computed(() => {
  const p = (ws.payload.value.brand_placement || {}) as Record<string, any>;
  if (!p || !p.enabled || !String(p.brand || "").trim()) return [];
  return [
    `品牌名：${p.brand}`,
    `产品或服务：${p.product || "未填写"}`,
    `允许露出的方式：${p.allowed || "按策划"}`,
    `必须出现的名称或原句：${p.required_text || "未填写"}`,
    `不能出现的表述或画面：${p.forbidden || "未填写"}`,
    `希望落在：${p.target || "按确认稿"}`,
    "植入不破坏人物动机和情节；确认稿正文和植入清单一起确认，改动含品牌的对白或动作后要重新确认。",
  ];
});
const tabs = computed(() => {
  const kind = ws.kind.value;
  const scriptTitle = kind === "graphic" ? `${ws.scriptWord.value}` : kind === "three" ? "资产说明" : "剧本";
  return [
    { id: "idea", name: "想法 / 小说" },
    { id: "structure", name: "结构" },
    { id: "script", name: scriptTitle },
    { id: "visual", name: "视觉设定" },
  ];
});
const confirmScriptLabel = computed(() => {
  if (ws.kind.value === "graphic" || ws.kind.value === "three") return `确认${ws.scriptWord.value}`;
  return t("writer.confirmScript");
});
const scriptHeading = computed(() => {
  if (ws.kind.value === "graphic") return ws.scriptWord.value;
  if (ws.kind.value === "three") return "资产说明";
  return t("writer.scriptTitle");
});
const tab = ref("script");
const skills = ref<{ id: string; name: string; can: string; group?: string; short_id?: string }[]>([]);
const pickedSkills = ref<string[]>([]);
const templatesText = ref("");
const saving = ref(false);
const skillNote = ref("");

async function loadSkills() {
  const data = await api<{ writer_skills: { id: string; name: string; can: string; group?: string; short_id?: string }[] }>("/api/workspace/capabilities");
  skills.value = data.writer_skills || [];
  const options = (ws.workspace.value?.combo.options || {}) as Record<string, any>;
  pickedSkills.value = [...(options.writer_skills || [])];
  templatesText.value = (options.writer_templates || []).join("，");
}

function toggleSkill(id: string) {
  pickedSkills.value = pickedSkills.value.includes(id)
    ? pickedSkills.value.filter((item) => item !== id)
    : [...pickedSkills.value, id];
}

async function saveSkills() {
  saving.value = true;
  skillNote.value = "";
  try {
    const current = ws.workspace.value?.combo;
    const options = { ...(current?.options || {}) } as Record<string, any>;
    options.writer_skills = [...pickedSkills.value];
    options.writer_templates = templatesText.value
      .replace(/，/g, ",")
      .split(",")
      .map((item) => item.trim())
      .filter(Boolean);
    await ws.saveCombo(current?.enabled || [], "custom", current?.flow_name || "", options);
    skillNote.value = "编剧方法已保存到这部作品的能力组合。";
  } catch (err) {
    skillNote.value = err instanceof Error ? err.message : "编剧方法没有保存";
  } finally {
    saving.value = false;
  }
}

onMounted(async () => {
  await loadSkills();
});
watch(
  () => ws.workspace.value?.combo.options,
  () => {
    const options = (ws.workspace.value?.combo.options || {}) as Record<string, any>;
    if (options.writer_skills) pickedSkills.value = [...options.writer_skills];
    if (options.writer_templates) templatesText.value = options.writer_templates.join("，");
  },
);
</script>
