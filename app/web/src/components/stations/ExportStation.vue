<template>
  <div>
    <section class="card">
      <h2>接活与交付</h2>
      <p class="muted">记下客户或委托方、截止日期、交付范围、约定修改次数和接活状态。超过约定修改次数时只提示，不自动改稿。归档不是删除，也不是回收站。</p>
      <div class="row">
        <div style="flex: 1; min-width: 200px">
          <label>客户或委托方</label>
          <input v-model="job.client" placeholder="例如：某某茶业" />
        </div>
        <div style="flex: 1; min-width: 160px">
          <label>截止日期</label>
          <input v-model="job.deadline" type="date" />
        </div>
        <div style="min-width: 150px">
          <label>接活状态</label>
          <select v-model="job.delivery_status">
            <option value="制作中">制作中</option>
            <option value="待客户确认">待客户确认</option>
            <option value="已交付">已交付</option>
          </select>
        </div>
        <div style="min-width: 130px">
          <label>约定修改次数</label>
          <input v-model="agreedText" type="number" min="0" placeholder="可不填" />
        </div>
      </div>
      <label>交付范围</label>
      <input v-model="job.scope" placeholder="例如：16:9 成片 1 条 + 9:16 竖版 1 条 + 剪映草稿" />
      <label class="row" style="margin-top: 10px">
        <input v-model="job.promo_authorized" type="checkbox" style="width: auto" />
        所有者已确认可宣发（作品目录「宣发」文件夹里的文件才会打进交付包）
      </label>
      <label>备注</label>
      <input v-model="job.note" placeholder="可不填" />
      <h3>授权说明</h3>
      <p class="muted">填写后会写进交付包的授权说明.txt；没填写显示待核对。</p>
      <div class="row">
        <div style="flex: 1; min-width: 180px">
          <label>肖像使用权</label>
          <input v-model="job.portrait_rights" placeholder="例如：演员授权书已签，待核对" />
        </div>
        <div style="flex: 1; min-width: 180px">
          <label>场地使用权</label>
          <input v-model="job.location_rights" placeholder="例如：茶馆场地授权已取得" />
        </div>
        <div style="flex: 1; min-width: 180px">
          <label>音乐使用权</label>
          <input v-model="job.music_rights" placeholder="例如：配乐为自制，无第三方音乐" />
        </div>
      </div>
      <div class="row" style="margin-top: 10px">
        <button type="button" :disabled="jobBusy" @click="saveJob">保存接活信息</button>
        <button class="secondary" type="button" :disabled="jobBusy" @click="doPackage">打交付包</button>
        <button class="secondary" type="button" :disabled="jobBusy" @click="doDeliver">标记已交付</button>
        <button class="secondary" type="button" :disabled="jobBusy" @click="toggleArchive">{{ info?.archived ? "取消归档" : "归档作品" }}</button>
        <button class="secondary" type="button" :disabled="jobBusy" @click="doDuplicate">复制成新项目</button>
        <button class="secondary" type="button" :disabled="jobBusy" @click="doNextSeason">下一季复用剧集圣经和角色</button>
        <button class="secondary" type="button" :disabled="jobBusy" @click="doCostSheet">导出费用清单</button>
      </div>
      <p v-if="jobNote" class="muted">{{ jobNote }}</p>
      <p v-if="info" class="muted">
        当前状态：{{ job.delivery_status }} · 修改轮次 {{ info.revision_rounds }}<span v-if="agreedText"> / 约定 {{ agreedText }}</span>
        <span v-if="info.archived"> · 已归档 {{ info.archived_at }}</span>
      </p>
      <p v-if="info?.revision_warning" class="muted">{{ info.revision_warning }}</p>
      <div v-if="info?.delivered_snapshot" class="banner">
        最近一次交付快照：{{ info.delivered_snapshot }}（再改再导出不会覆盖这里的文件）
      </div>
      <div v-for="(item, index) in info?.delivery_history || []" :key="'dh-' + index" class="muted">
        {{ item.at }} · {{ (item.files || []).join("、") }}
      </div>
      <label>记下客户确认</label>
      <div class="row">
        <input v-model="confirmNote" placeholder="例如：客户确认第 2 版画面" style="max-width: 360px" />
        <button class="secondary" type="button" :disabled="jobBusy" @click="recordConfirm">记下客户确认</button>
      </div>
      <div v-for="(item, index) in info?.client_confirmations || []" :key="'cc-' + index" class="muted">
        {{ item.at }} · {{ item.note }}
      </div>
      <p v-if="packageInfo" class="muted">
        交付包：<a :href="packageInfo.url" target="_blank">{{ packageInfo.file }}</a>（{{ packageInfo.entries.length }} 个文件{{ packageInfo.promo_included ? "，含宣发文件" : "" }}）
      </p>
      <p v-if="costInfo" class="muted">费用清单：<a :href="costInfo.url" target="_blank">{{ costInfo.file }}</a></p>
    </section>

    <section class="card">
      <h2>影视公司表格</h2>
      <p class="muted">按确认稿和分镜导出分场表、对白表、角色表，写到作品输出目录的表格文件夹。</p>
      <div class="row">
        <button class="secondary" type="button" :disabled="jobBusy" @click="doExportTables">导出分场表、对白表、角色表</button>
      </div>
      <p v-if="tablesNote" class="muted">{{ tablesNote }}</p>
      <div v-if="tablesFiles.length">
        <div v-for="item in tablesFiles" :key="item.name" class="muted">{{ item.name }}：<a :href="item.url" target="_blank">{{ item.file }}</a></div>
      </div>
    </section>
    <section class="card" v-if="ws.project.value?.kind === 'graphic'">
      <h2>印刷 PDF（带出血）</h2>
      <p class="muted">填写印刷尺寸和出血（毫米）后，成片确认了才能导出带出血的印刷 PDF。没填写时不导出，也不编造毫米数。</p>
      <div class="row">
        <div>
          <label>宽（毫米）</label>
          <input v-model.number="printWidth" type="number" min="0.1" step="0.1" placeholder="可不填" style="width: 120px" />
        </div>
        <div>
          <label>高（毫米）</label>
          <input v-model.number="printHeight" type="number" min="0.1" step="0.1" placeholder="可不填" style="width: 120px" />
        </div>
        <div>
          <label>出血（毫米）</label>
          <input v-model.number="printBleed" type="number" min="0" step="0.1" placeholder="可不填" style="width: 120px" />
        </div>
        <button class="secondary" type="button" :disabled="jobBusy" @click="savePrintSpec">保存印刷规格</button>
        <button type="button" :disabled="jobBusy || !ws.payload.value.film_confirmed" @click="doExportPrintPdf">导出印刷 PDF</button>
      </div>
      <p v-if="printNote" class="muted">{{ printNote }}</p>
      <p v-if="ws.payload.value.print_spec?.width_mm">
        已填印刷规格：{{ ws.payload.value.print_spec.width_mm }}×{{ ws.payload.value.print_spec.height_mm }} mm，出血 {{ ws.payload.value.print_spec.bleed_mm ?? 0 }} mm
      </p>
      <p v-if="ws.payload.value.print_pdf?.file" class="muted">
        印刷 PDF：<a :href="printPdfUrl" target="_blank">{{ ws.payload.value.print_pdf.file }}</a>
        （页面 {{ ws.payload.value.print_pdf.page_mm?.join(" × ") }} mm，{{ ws.payload.value.print_pdf.note }}）
      </p>
    </section>
    <section class="card" v-if="ws.project.value?.kind === 'promo'">
      <h2>广告多时长多画幅版本</h2>
      <p class="muted">同一条已确认广告可以一次导出 15 秒和 30 秒，以及横、竖、方画幅。导出前按比例检查竖屏安全区（只写比例，不写具体平台像素）。成片时长不够的版本会跳过并说明，不编造或循环填充。</p>
      <h3>复用已确认的品牌元素</h3>
      <p class="muted">品牌标识、片尾和行动号召来自资产库，并要在这里确认后才复用；只用于宣传广告。</p>
      <div class="row">
        <div style="flex: 1; min-width: 180px">
          <label>品牌标识（资产库）</label>
          <select v-model="brandKit.logo_asset_id">
            <option value="">不使用</option>
            <option v-for="item in assetOptions" :key="'lg-' + item.id" :value="item.id">{{ item.name }}</option>
          </select>
        </div>
        <div style="flex: 1; min-width: 180px">
          <label>品牌片尾图（资产库，可选）</label>
          <select v-model="brandKit.endcard_asset_id">
            <option value="">不使用</option>
            <option v-for="item in assetOptions" :key="'ec-' + item.id" :value="item.id">{{ item.name }}</option>
          </select>
        </div>
      </div>
      <div class="row">
        <div style="flex: 1; min-width: 200px">
          <label>行动号召（CTA）</label>
          <input v-model="brandKit.cta_text" placeholder="例如：现在就来尝一杯" />
        </div>
        <div style="flex: 1; min-width: 200px">
          <label>底部说明（可选）</label>
          <input v-model="brandKit.footer_text" placeholder="例如：品牌标识与片尾已确认" />
        </div>
      </div>
      <label class="row" style="margin-top: 6px">
        <input v-model="brandKit.confirmed" type="checkbox" style="width: auto" />
        已确认复用这些品牌标识、片尾和行动号召
      </label>
      <div class="row" style="margin-top: 6px">
        <button class="secondary" type="button" :disabled="jobBusy" @click="saveBrandKit">保存品牌复用设置</button>
      </div>
      <h3>导出选项</h3>
      <div class="row">
        <label class="row" style="margin: 0; width: auto"><input v-model="adDurations" type="checkbox" :value="15" style="width: auto" /> 15 秒</label>
        <label class="row" style="margin: 0; width: auto"><input v-model="adDurations" type="checkbox" :value="30" style="width: auto" /> 30 秒</label>
        <label class="row" style="margin: 0; width: auto"><input v-model="adAspects" type="checkbox" value="16:9" style="width: auto" /> 横 16:9</label>
        <label class="row" style="margin: 0; width: auto"><input v-model="adAspects" type="checkbox" value="9:16" style="width: auto" /> 竖 9:16</label>
        <label class="row" style="margin: 0; width: auto"><input v-model="adAspects" type="checkbox" value="1:1" style="width: auto" /> 方 1:1</label>
        <label class="row" style="margin: 0; width: auto"><input v-model="adUseBrand" type="checkbox" style="width: auto" /> 复用已确认品牌元素</label>
      </div>
      <div class="row" style="margin-top: 8px">
        <button class="secondary" type="button" :disabled="jobBusy || !ws.payload.value.film_confirmed || !adDurations.length || !adAspects.length" @click="doExportAdVersions">导出广告版本</button>
        <span v-if="!ws.payload.value.film_confirmed" class="muted">确认成片后才能导出。</span>
      </div>
      <p v-if="adNote" class="muted">{{ adNote }}</p>
      <div v-for="item in adVersions" :key="item.file" class="muted">
        {{ item.duration }} 秒 · {{ item.aspect }} · {{ item.width }}×{{ item.height }} · {{ item.file }}
        <span v-if="item.safe_zone"> · 竖屏安全区检查通过（{{ item.safe_zone.safe_box_ratio }}）</span>
        <span v-if="item.brand_applied"> · 已复用品牌元素</span>
      </div>
      <div v-for="item in adSkipped" :key="'skip-' + item.duration" class="muted">跳过 {{ item.duration }} 秒：{{ item.reason }}</div>
    </section>
    <section class="card">
      <h2>粗报价</h2>
      <p class="muted">{{ quote?.note || "读取中…" }}</p>
      <div v-if="quote" class="row">
        <span>目标时长：{{ quote.duration }} 秒</span>
        <span>已写分镜：{{ quote.shot_count }} 个（合计 {{ quote.planned_seconds }} 秒）</span>
        <span>已调用模型：{{ quote.calls }} 次</span>
        <span>已按已核对单价估算：{{ quote.known_yuan }} 元</span>
        <span>价格待核对只记次数：{{ quote.unknown_calls }} 次</span>
        <span>阶段：{{ quote.stage }}</span>
      </div>
    </section>

    <section class="card">
      <h2>导出</h2>
      <p v-if="!ws.payload.value.film_confirmed" class="muted">确认成片后才能导出。</p>
      <div v-if="ws.payload.value.film_confirmed">
        <label>样片水印</label>
        <select v-model="ws.watermarkId.value">
          <option value="">按设置里选定的水印（没有时标出样片）</option>
          <option v-for="item in watermarks" :key="item.id" :value="item.id">{{ item.name }}（{{ item.kind === "image" ? "图片" : "文字" }}）</option>
        </select>
        <p class="muted">水印在设置页按账号保存，可上传文字水印和图片水印。</p>
        <label class="row" style="margin-top: 8px">
          <input v-model="ws.filmWatermark.value" type="checkbox" style="width: auto" />
          正式成片也加上这个水印（默认不加）
        </label>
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
        <p class="muted" v-if="ws.payload.value.film_watermark_reason">{{ ws.payload.value.film_watermark_reason }}</p>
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
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../../api/client";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

type JobInfo = {
  job: Record<string, any>;
  revision_rounds: number;
  revision_over: boolean;
  revision_warning: string;
  client_confirmations: { at: string; note: string }[];
  delivery_history: { at: string; snapshot: string; files: string[] }[];
  delivered_snapshot: string;
  archived: boolean;
  archived_at: string;
};
type WatermarkItem = { id: string; name: string; kind: string; text?: string };

const ws = useWorkspace();
const route = useRoute();
const router = useRouter();
const platforms = ref<string[]>(["16:9", "9:16", "1:1", "4:3", "3:4"]);
const platformPicked = ref<string[]>([]);
const platformBusy = ref(false);
const platformNote = ref("");

const job = reactive({
  client: "",
  deadline: "",
  delivery_status: "制作中",
  scope: "",
  promo_authorized: false,
  note: "",
  portrait_rights: "",
  location_rights: "",
  music_rights: "",
});
const agreedText = ref("");
const jobBusy = ref(false);
const jobNote = ref("");
const info = ref<JobInfo | null>(null);
const confirmNote = ref("");
const packageInfo = ref<{ url: string; file: string; entries: string[]; promo_included: boolean } | null>(null);
const costInfo = ref<{ url: string; file: string } | null>(null);
const quote = ref<{
  duration: number;
  shot_count: number;
  planned_seconds: number;
  calls: number;
  known_yuan: number;
  unknown_calls: number;
  stage: string;
  note: string;
} | null>(null);
const watermarks = ref<WatermarkItem[]>([]);
const tablesNote = ref("");
const assetOptions = ref<{ id: string; name: string; kind: string }[]>([]);
const brandKit = reactive({ logo_asset_id: "", endcard_asset_id: "", cta_text: "", footer_text: "", confirmed: false });
const adDurations = ref<number[]>([15, 30]);
const adAspects = ref<string[]>(["16:9", "9:16", "1:1"]);
const adUseBrand = ref(true);
const adNote = ref("");
const adVersions = computed(() => ((ws.payload.value.ad_versions?.items || []) as Record<string, any>[]));
const adSkipped = computed(() => ((ws.payload.value.ad_versions?.skipped || []) as Record<string, any>[]));

function syncBrandKit() {
  const kit = (ws.payload.value.ad_brand || {}) as Record<string, any>;
  brandKit.logo_asset_id = String(kit.logo_asset_id || "");
  brandKit.endcard_asset_id = String(kit.endcard_asset_id || "");
  brandKit.cta_text = String(kit.cta_text || "");
  brandKit.footer_text = String(kit.footer_text || "");
  brandKit.confirmed = Boolean(kit.confirmed);
}

async function saveBrandKit() {
  jobBusy.value = true;
  adNote.value = "";
  try {
    await ws.saveAdBrand({ ...brandKit });
    adNote.value = "品牌复用设置已保存。";
    await ws.loadWorkspace("export");
  } catch (err) {
    adNote.value = err instanceof Error ? err.message : "品牌复用设置没有保存";
  } finally {
    jobBusy.value = false;
  }
}

async function doExportAdVersions() {
  jobBusy.value = true;
  adNote.value = "";
  try {
    const result = (await ws.exportAdVersions(adDurations.value, adAspects.value, adUseBrand.value)) as { items?: unknown[]; skipped?: unknown[]; safe_zone_note?: string };
    adNote.value = `已导出 ${(result.items || []).length} 个广告版本。${result.safe_zone_note || ""}`;
    await ws.loadWorkspace("export");
  } catch (err) {
    adNote.value = err instanceof Error ? err.message : "广告版本没有导出";
  } finally {
    jobBusy.value = false;
  }
}

async function loadAssetOptions() {
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; readonly?: boolean; file?: string }[] }>("/api/asset-library");
    assetOptions.value = (data.items || []).filter((item) => !item.readonly && ["logo", "scene", "prop", "character"].includes(item.kind) && item.file);
  } catch {
    assetOptions.value = [];
  }
}
const tablesFiles = ref<{ name: string; file: string; url: string }[]>([]);
const printWidth = ref<number | string>("");
const printHeight = ref<number | string>("");
const printBleed = ref<number | string>("");
const printNote = ref("");

const printPdfUrl = computed(() => {
  const rel = String(ws.payload.value.print_pdf?.file || "");
  const match = rel.match(/^outputs\/(.+)$/);
  return match ? `/media/${match[1]}` : rel;
});

function mediaUrl(rel: string) {
  const match = rel.match(/^outputs\/(.+)$/);
  return match ? `/media/${match[1]}` : rel;
}

function syncPrintSpec() {
  const spec = (ws.payload.value.print_spec || {}) as Record<string, any>;
  printWidth.value = spec.width_mm ?? "";
  printHeight.value = spec.height_mm ?? "";
  printBleed.value = spec.bleed_mm ?? "";
}

function syncTables() {
  const files = (ws.payload.value.tables_export?.files || {}) as Record<string, string>;
  tablesFiles.value = Object.entries(files).map(([name, file]) => ({ name, file, url: mediaUrl(String(file)) }));
}

async function savePrintSpec() {
  jobBusy.value = true;
  printNote.value = "";
  try {
    const spec: Record<string, number | null> = {
      width_mm: printWidth.value === "" ? null : Number(printWidth.value),
      height_mm: printHeight.value === "" ? null : Number(printHeight.value),
      bleed_mm: printBleed.value === "" ? null : Number(printBleed.value),
    };
    await api(`/api/projects/${ws.projectId.value}/intake`, {
      method: "POST",
      body: JSON.stringify({ print_spec: spec }),
    });
    printNote.value = "印刷规格已保存。";
    await ws.load(true);
  } catch (err) {
    printNote.value = err instanceof Error ? err.message : "印刷规格没有保存";
  } finally {
    jobBusy.value = false;
  }
}

async function doExportPrintPdf() {
  jobBusy.value = true;
  printNote.value = "";
  try {
    await ws.exportPrintPdf();
    printNote.value = "印刷 PDF 已导出。";
  } catch (err) {
    printNote.value = err instanceof Error ? err.message : "印刷 PDF 没有导出";
  } finally {
    jobBusy.value = false;
  }
}

async function doExportTables() {
  jobBusy.value = true;
  tablesNote.value = "";
  try {
    await ws.exportTables();
    await ws.load(true);
    tablesNote.value = "分场表、对白表、角色表已导出。";
    syncTables();
  } catch (err) {
    tablesNote.value = err instanceof Error ? err.message : "表格没有导出";
  } finally {
    jobBusy.value = false;
  }
}

const platformExports = computed<{ ratio: string; width: number; height: number; file: string }[]>(() => {
  const data = (ws.payload.value.platform_exports || {}) as Record<string, any>;
  return Object.entries(data).map(([ratio, item]) => {
    const row = (item || {}) as Record<string, any>;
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

function fillJob(data: JobInfo) {
  info.value = data;
  const source = data.job || {};
  job.client = String(source.client || "");
  job.deadline = String(source.deadline || "");
  job.delivery_status = String(source.delivery_status || "制作中");
  job.scope = String(source.scope || "");
  job.promo_authorized = Boolean(source.promo_authorized);
  job.note = String(source.note || "");
  job.portrait_rights = String(source.portrait_rights || "");
  job.location_rights = String(source.location_rights || "");
  job.music_rights = String(source.music_rights || "");
  agreedText.value = source.agreed_revisions === null || source.agreed_revisions === undefined || source.agreed_revisions === ""
    ? ""
    : String(source.agreed_revisions);
}

async function loadJob() {
  try {
    const data = await api<JobInfo>(`/api/projects/${ws.projectId.value}/job`);
    fillJob(data);
  } catch {
    /* 新作品还没有接活信息 */
  }
}

async function loadQuote() {
  try {
    quote.value = await api(`/api/projects/${ws.projectId.value}/quote`);
  } catch {
    quote.value = null;
  }
}

async function loadWatermarks() {
  try {
    const data = await api<{ items: WatermarkItem[]; selected: string }>("/api/watermarks");
    watermarks.value = data.items || [];
    if (!ws.watermarkId.value && data.selected) ws.watermarkId.value = data.selected;
  } catch {
    watermarks.value = [];
  }
}

async function saveJob() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const agreed = agreedText.value.trim() === "" ? null : Number(agreedText.value);
    const data = await api<JobInfo>(`/api/projects/${ws.projectId.value}/job`, {
      method: "POST",
      body: JSON.stringify({ ...job, agreed_revisions: agreed }),
    });
    fillJob(data);
    jobNote.value = "接活信息已保存。";
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : "接活信息没有保存";
  } finally {
    jobBusy.value = false;
  }
}

async function recordConfirm() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<JobInfo>(`/api/projects/${ws.projectId.value}/client-confirm`, {
      method: "POST",
      body: JSON.stringify({ text: confirmNote.value }),
    });
    fillJob(data);
    confirmNote.value = "";
    jobNote.value = "已记下客户确认。";
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : "客户确认没有记下";
  } finally {
    jobBusy.value = false;
  }
}

async function doDeliver() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<JobInfo>(`/api/projects/${ws.projectId.value}/deliver`, { method: "POST" });
    fillJob(data);
    jobNote.value = "已标记已交付，并保存交付快照。之后再改再导出不会覆盖快照。";
    await ws.load(true);
    await ws.loadWorkspace("export");
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : "没有标记为已交付";
  } finally {
    jobBusy.value = false;
  }
}

async function toggleArchive() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<JobInfo>(`/api/projects/${ws.projectId.value}/archive`, {
      method: "POST",
      body: JSON.stringify({ archived: !(info.value?.archived) }),
    });
    fillJob(data);
    jobNote.value = data.archived ? "已归档。归档不是删除，也不是回收站，可以在工作台取消归档。" : "已取消归档。";
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : "归档状态没有保存";
  } finally {
    jobBusy.value = false;
  }
}

async function doDuplicate() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<{ id: string; name: string }>(`/api/projects/${ws.projectId.value}/duplicate`, { method: "POST" });
    await router.push(`/project/${data.id}/studio/home`);
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : "作品没有复制";
  } finally {
    jobBusy.value = false;
  }
}

async function doPackage() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    packageInfo.value = await api(`/api/projects/${ws.projectId.value}/package`, { method: "POST" });
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : "交付包没有打成";
  } finally {
    jobBusy.value = false;
  }
}

async function doNextSeason() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<{ id: string; name: string }>(`/api/projects/${ws.projectId.value}/next-season`, { method: "POST" });
    await router.push(`/project/${data.id}/studio/writer`);
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : "下一季没有建好";
  } finally {
    jobBusy.value = false;
  }
}

async function doCostSheet() {
  jobBusy.value = true;
  jobNote.value = "";
  try {
    const data = await api<{ url: string; file: string }>(`/api/projects/${ws.projectId.value}/cost-sheet`, { method: "POST" });
    costInfo.value = data;
    await loadQuote();
  } catch (err) {
    jobNote.value = err instanceof Error ? err.message : "费用清单没有导出";
  } finally {
    jobBusy.value = false;
  }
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

watch(
  () => ws.projectId.value,
  () => {
    void loadJob();
    void loadQuote();
    syncPrintSpec();
    syncTables();
    syncBrandKit();
  },
);
watch(
  () => ws.payload.value.ad_brand,
  () => syncBrandKit(),
  { immediate: true, deep: true },
);
watch(
  () => ws.payload.value.print_spec,
  () => syncPrintSpec(),
  { immediate: true, deep: true },
);
watch(
  () => ws.payload.value.tables_export,
  () => syncTables(),
  { immediate: true, deep: true },
);

onMounted(async () => {
  try {
    const options = await api<{ platforms: string[] }>("/api/workspace/options");
    if (options.platforms?.length) platforms.value = options.platforms;
  } catch {
    /* 使用默认规格 */
  }
  platformPicked.value = [...(ws.payload.value.platform_wanted || [])];
  if (!platformPicked.value.length) platformPicked.value = [...platforms.value];
  await Promise.all([loadJob(), loadQuote(), loadWatermarks(), loadAssetOptions()]);
});
</script>
