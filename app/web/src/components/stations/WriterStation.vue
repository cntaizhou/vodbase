<template>
  <div>
    <section class="card" v-if="units?.enabled && units.items.length">
      <h2>按{{ units.unit_type || "段" }}推进</h2>
      <p class="muted">
        先完成当前一{{ units.unit_type || "段" }}，确认后再进入下一{{ units.unit_type || "段" }}。已确认的保留结果，后面失败可以从失败处继续。
        <span v-if="units.mode === 'compose'">{{ units.whole_source || "全部确认后先合成整稿，再看整片。" }}</span>
        <span v-else>每{{ units.unit_type || "段" }}单独确认和确认成片；没确认的{{ units.unit_type || "段" }}不能拿去正式生成。</span>
      </p>
      <div class="row" style="margin-bottom: 8px">
        <span v-for="item in units.items" :key="item.id" class="status-pill" :class="item.index === units.index ? 'ok' : ''">
          {{ item.label }} · {{ item.status }}
        </span>
      </div>
      <div class="row">
        <span v-if="units.items[units.index]">当前：{{ units.items[units.index].label }} · {{ units.items[units.index].status }}
          <span v-if="units.items[units.index].error" class="muted"> · {{ units.items[units.index].error }}</span>
        </span>
        <button class="secondary" type="button" :disabled="ws.busy.value || units.index <= 0" @click="ws.prevUnit()">上一{{ units.unit_type || "段" }}</button>
        <button class="secondary" type="button" :disabled="ws.busy.value || units.index >= units.items.length - 1" @click="ws.nextUnit()">下一{{ units.unit_type || "段" }}</button>
        <template v-if="units.mode === 'episode' && units.items[units.index]?.film_confirmed">
          <button
            type="button"
            :disabled="ws.busy.value || units.index >= units.items.length - 1"
            @click="ws.nextUnit()"
          >
            这一{{ units.unit_type || "段" }}成片已确认，进入下一{{ units.unit_type || "段" }}
          </button>
        </template>
      </div>
      <p v-if="units.whole_composed" class="muted">各{{ units.unit_type || "段" }}已确认并合成整稿。整稿确认后再写整片分镜、看成片；各{{ units.unit_type || "段" }}确认不代替整片成片确认。</p>
      <div class="row" style="margin-top: 8px">
        <label class="row" style="margin: 0; width: auto">
          <span class="muted">{{ units.unit_type || "段" }}数</span>
          <input v-model.number="unitCount" type="number" min="1" max="60" style="width: 80px" />
        </label>
        <button class="secondary" type="button" :disabled="ws.busy.value" @click="ws.updateUnitCount(unitCount)">保存段数</button>
        <button class="secondary" type="button" :disabled="ws.busy.value" @click="ws.planUnitRoutes()">按分段排镜头路线</button>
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
      <div class="row" style="margin-bottom: 10px">
        <button
          v-for="item in tabs"
          :key="item.id"
          type="button"
          :class="item.id === tab ? '' : 'secondary'"
          @click="tab = item.id"
        >
          {{ item.name }}
        </button>
      </div>

      <div v-if="tab === 'idea'">
        <h2>想法与小说</h2>
        <p class="muted">这里是立项时写下的想法和导入的小说。需要改写时，可以在陈景天对话里说「改成……」。</p>
        <label>想法</label>
        <pre class="plain">{{ ws.payload.value.idea || "还没有填写想法。" }}</pre>
        <label>小说或参考稿</label>
        <pre class="plain">{{ ws.payload.value.novel || "还没有导入小说。" }}</pre>
        <div v-if="(ws.payload.value.novel_chapters || []).length" style="margin-top: 10px">
          <h3>已导入章节</h3>
          <div class="row">
            <button
              v-for="item in ws.payload.value.novel_chapters"
              :key="'wc-' + item.index"
              type="button"
              :class="item.index === ws.payload.value.novel_chapter_index ? '' : 'secondary'"
              @click="ws.loadChapter(item.index)"
            >
              {{ item.title }}（{{ item.chars }} 字）
            </button>
          </div>
        </div>
        <div style="margin-top: 12px">
          <h3>小说分析</h3>
          <p class="muted">提取人物、人物关系、情节线、场景、关键事件，并给出适合先改编的章节范围。分析结果可以回看，不代替确认剧本。</p>
          <div class="row">
            <input v-model="rangeText" placeholder="希望先改编的章节范围（可不填）" style="max-width: 280px" />
            <button class="secondary" type="button" :disabled="analyzing" @click="runAnalysis">{{ analyzing ? "分析中…" : "分析这部小说" }}</button>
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
              <summary>逐章分析明细</summary>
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
        <h2>结构与编剧方法</h2>
        <p class="muted">结构由编剧环节写出，确认剧本前可以回改。选用编剧技能和参考模板后，写入这部作品的能力组合，下次写策划和稿时会按选用的方法执行。</p>
        <pre class="plain">{{ ws.payload.value.plan || "还没有写出结构。可以回到主工作台用陈景天或一键生成先写策划。" }}</pre>
        <h3>选用编剧技能</h3>
        <div class="row">
          <label v-for="item in skills" :key="item.id" class="row" style="margin: 0; width: auto" :title="item.can">
            <input type="checkbox" style="width: auto" :checked="pickedSkills.includes(item.id)" @change="toggleSkill(item.id)" />
            <span>{{ item.name }}</span>
          </label>
        </div>
        <label>参考模板或结构要求</label>
        <input v-model="templatesText" placeholder="例如：三幕结构，开头 3 秒给钩子" />
        <div class="row" style="margin-top: 10px">
          <button type="button" :disabled="saving" @click="saveSkills">{{ saving ? "保存中…" : "保存编剧方法" }}</button>
        </div>
        <p v-if="skillNote" class="muted">{{ skillNote }}</p>
      </div>

      <div v-else-if="tab === 'script'">
        <h2>确认剧本</h2>
        <button class="secondary" @click="ws.saveAsTemplate" :disabled="ws.busy.value">{{ t("project.saveTemplate") }}</button>
        <p v-if="!ws.payload.value.script_confirmed && ws.payload.value.script" class="muted">{{ ws.scriptConfirmHint.value }}</p>
        <p v-if="ws.payload.value.input_mode === 'script'" class="muted">导入的现成稿：确认前后面不能正式生成。可以在下面直接改，或在陈景天对话里说「改成……」，系统只改这一份稿，不会丢掉重写。</p>
        <p v-if="ws.payload.value.input_mode === 'novel' && ws.payload.value.novel_chapter_title" class="muted">当前读取的小说章节：{{ ws.payload.value.novel_chapter_title }}</p>
        <textarea v-model="ws.script.value" rows="14" @input="ws.dirty.value = true"></textarea>
        <div v-if="placementSummary.length" class="banner" style="margin-top: 8px">
          <strong>植入清单（和剧本正文一起确认）</strong>
          <div v-for="(note, index) in placementSummary" :key="'pl-' + index" class="muted">{{ note }}</div>
        </div>
        <div v-if="(ws.payload.value.placement_confirmation || []).length" class="banner">
          <strong>确认时的植入核对</strong>
          <div v-for="(note, index) in ws.payload.value.placement_confirmation" :key="'pc-' + index" class="muted">{{ note }}</div>
        </div>
        <p v-if="ws.payload.value.spoken_seconds" class="muted">旁白和口播按真实配音对照：{{ ws.payload.value.spoken_seconds }} 秒。目标时长 {{ ws.payload.value.duration }} 秒。系统不编造语速。</p>
        <div class="row" style="margin-top: 10px">
          <button class="secondary" @click="ws.saveScript">保存修改</button>
          <button class="secondary" @click="ws.revert">退回上一版</button>
          <button class="confirm-pop" @click="ws.confirmScript" :disabled="ws.payload.value.script_confirmed || !ws.script.value.trim() || ws.busy.value">确认剧本</button>
        </div>
      </div>

      <div v-else>
        <h2>视觉设定</h2>
        <p class="muted">视觉设定和连戏锁在数字资产台与导演拍摄台维护。</p>
        <pre class="plain">{{ ws.payload.value.visual_bible || "还没有写出视觉设定。确认剧本并做出定妆后会出现在这里。" }}</pre>
        <div class="row" style="margin-top: 10px">
          <button class="secondary" type="button" @click="$emit('open', 'assets')">去数字资产台</button>
          <button class="secondary" type="button" @click="$emit('open', 'director')">去导演拍摄台</button>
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
const tabs = [
  { id: "idea", name: "想法 / 小说" },
  { id: "structure", name: "结构" },
  { id: "script", name: "剧本" },
  { id: "visual", name: "视觉设定" },
];
const tab = ref("script");
const skills = ref<{ id: string; name: string; can: string }[]>([]);
const pickedSkills = ref<string[]>([]);
const templatesText = ref("");
const saving = ref(false);
const skillNote = ref("");

async function loadSkills() {
  const data = await api<{ writer_skills: { id: string; name: string; can: string }[] }>("/api/workspace/capabilities");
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
