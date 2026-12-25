<template>
  <main class="page">
    <section class="card">
      <h1>{{ t("settings.title") }}</h1>
      <label>{{ t("settings.language") }}</label>
      <select v-model="language">
        <option value="zh-CN">{{ t("lang.zh") }}</option>
        <option value="en">{{ t("lang.en") }}</option>
      </select>
      <label style="margin-top: 12px">输出目录（默认开发目录下的 outputs/）</label>
      <input v-model="outputDir" placeholder="outputs/" />
      <p class="muted">输出目录必须在开发目录内，例如 outputs/ 或 outputs/新目录。实际位置：{{ outputDirResolved || "outputs/" }}</p>
      <label style="margin-top: 12px">默认画幅</label>
      <select v-model="defaultAspect">
        <option v-for="item in allowedAspects" :key="item" :value="item">{{ item }}</option>
      </select>
      <div style="margin-top: 12px">
        <div>平台规格默认预设（到导出台时可以再用）</div>
        <div class="row" style="flex-wrap: wrap; gap: 12px">
          <label v-for="item in allowedAspects" :key="item" class="row" style="margin: 0; width: auto">
            <input
              type="checkbox"
              style="width: auto"
              :value="item"
              :checked="defaultPlatforms.includes(item)"
              @change="togglePlatform(item)"
            />
            <span>{{ item }}</span>
          </label>
        </div>
      </div>
      <label style="margin-top: 12px">回收站保留时长（天，0 表示不自动清理）</label>
      <input v-model.number="trashRetentionDays" type="number" min="0" max="3650" style="max-width: 140px" />
      <p class="muted">超过保留时长的回收站作品会在打开回收站或保存设置时自动清理。当前回收站 {{ trashCount }} 部。</p>
      <label style="margin-top: 12px">项目费用上限（元，可不填）</label>
      <input v-model="costLimit" placeholder="不填表示不设上限" />
      <div class="row" style="margin-top: 12px">
        <button @click="save">保存</button>
      </div>
      <p class="muted">{{ message }}</p>
    </section>
    <section class="card">
      <h2>用量与费用</h2>
      <p class="muted">按项目查看调用次数、成功与失败、耗时和费用估算。价格待核对的模型只记次数；界面不显示完整密钥。</p>
      <div class="row" style="margin-top: 8px">
        <router-link class="btn secondary" to="/usage">查看用量与费用</router-link>
      </div>
    </section>
    <section class="card">
      <h2>环境检查</h2>
      <p class="muted">本机检查 Node、Python、FFmpeg、Git 和显卡。不会读取或写入密钥。</p>
      <div class="row" style="margin-top: 8px">
        <button class="secondary" type="button" :disabled="checkingEnv" @click="runEnvCheck">
          {{ checkingEnv ? "正在检查…" : "检查本机环境" }}
        </button>
      </div>
      <div v-if="envResult" style="margin-top: 10px">
        <p>
          总体：<strong>{{ envResult.ready ? "环境可用" : "缺少运行环境，请按下面补齐" }}</strong>
        </p>
        <p>Node：{{ envResult.node }}</p>
        <p>Python：{{ envResult.python }}</p>
        <p>FFmpeg：{{ envResult.ffmpeg }}</p>
        <p>Git：{{ envResult.git }}</p>
        <p>显卡：{{ envResult.gpu }}<span v-if="envResult.gpu_detail"> · {{ envResult.gpu_detail }}</span></p>
      </div>
    </section>
    <section class="card">
      <h2>本机备份与恢复</h2>
      <p class="muted">
        一键备份作品、数据库、水印、库文件、模板和非密钥设置，放在开发目录的 backups/。备份或恢复前会先关闭本机相关服务，完成后自动重启服务；页面可能需要稍等刷新。密钥文件不读取、不写入，也不放进备份。
      </p>
      <div class="row" style="margin-top: 8px">
        <input v-model="backupNote" placeholder="备份备注，可不填" style="max-width: 260px" />
        <button class="secondary" type="button" :disabled="backupBusy" @click="createBackup">一键备份</button>
        <button class="secondary" type="button" @click="loadBackups">刷新备份列表</button>
      </div>
      <p class="muted">{{ backupMessage }}</p>
      <div v-if="!backups.length" class="muted">backups/ 里还没有备份。</div>
      <div v-for="item in backups" :key="item.name" class="row" style="justify-content: space-between; gap: 12px; margin: 6px 0">
        <span>
          <strong>{{ item.name }}</strong>
          <span class="muted"> · {{ Math.max(1, Math.round(item.bytes / 1024 / 1024)) }} MB</span>
          <span v-if="item.kind === 'pre-restore'" class="muted"> · 恢复前自动留存</span>
          <span v-if="item.note" class="muted"> · {{ item.note }}</span>
          <span v-if="item.created_at" class="muted"> · {{ item.created_at }}</span>
        </span>
        <button class="secondary" type="button" :disabled="backupBusy" @click="restoreBackup(item.name)">从这份恢复</button>
      </div>
    </section>
    <section class="card">
      <h2>自带字体</h2>
      <p class="muted">系统按用途自动选用，不需要在每部作品里挑选字体。自带字体均为 SIL Open Font License 1.1；阿里巴巴普惠体、MiSans、OPPO Sans 不随千幕分发。</p>
      <div v-for="item in fontItems" :key="item.id" style="margin: 6px 0">
        <strong>{{ item.name }}</strong>
        <span class="muted"> · {{ item.uses }} · {{ item.license }}</span>
        <span v-if="!item.installed" class="muted"> · 缺少字体文件</span>
        <a :href="fontUrl(item)" target="_blank" rel="noreferrer" class="muted" style="margin-left: 8px">许可证与声明</a>
      </div>
    </section>
    <section class="card">
      <h2>水印管理</h2>
      <p class="muted">水印按当前账号保存，一个账号看不到也用不到另一个账号的水印。支持文字水印和图片水印，可以设多个，导出样片或成片时选一个使用。导出样片时默认使用这里选定的水印；正式成片默认不加。</p>
      <div v-if="!watermarks.length" class="muted">还没有水印。</div>
      <div v-for="item in watermarks" :key="item.id" class="row" style="justify-content: space-between; margin: 6px 0">
        <label class="row" style="margin: 0">
          <input type="radio" name="wm-selected" style="width: auto" :checked="selected === item.id" @change="chooseWatermark(item.id)" />
          <span>
            <strong>{{ item.name }}</strong>
            <span class="muted"> · {{ item.kind === "image" ? "图片水印" : "文字水印" }}</span>
            <span v-if="item.text" class="muted"> · {{ item.text }}</span>
          </span>
        </label>
        <button class="secondary" type="button" @click="removeWatermark(item.id)">删掉</button>
      </div>
      <div class="row" style="margin-top: 8px">
        <button class="secondary" type="button" :disabled="!selected" @click="chooseWatermark('')">不使用选定水印</button>
      </div>
      <h3>加一个文字水印</h3>
      <div class="row">
        <input v-model="textName" placeholder="名称，例如：样片 请勿外传" style="max-width: 220px" />
        <input v-model="textValue" placeholder="水印文字" style="max-width: 260px" />
        <button class="secondary" type="button" @click="addTextWatermark">添加文字水印</button>
      </div>
      <h3>加一个图片水印</h3>
      <div class="row">
        <input v-model="imageName" placeholder="名称，可不填" style="max-width: 220px" />
        <input type="file" accept="image/png,image/jpeg,image/webp" @change="onImageFile" style="max-width: 260px" />
        <button class="secondary" type="button" :disabled="!imageFile" @click="addImageWatermark">添加图片水印</button>
      </div>
      <p class="muted">{{ watermarkMessage }}</p>
    </section>
    <section class="card">
      <h2>指挥接口密钥</h2>
      <p class="muted">密钥保存在开发目录的 config/agent.local.json，不提交 Git。设置页只显示掩码。重新生成后，旧密钥立即失效。</p>
      <p>当前账号：{{ agentAccount || "local" }}</p>
      <p>密钥掩码：{{ agentMasked || "还没有生成" }}</p>
      <div class="row" style="margin-top: 12px">
        <button class="secondary" @click="regenKey">重新生成</button>
      </div>
      <p class="muted">{{ keyMessage }}</p>
    </section>
    <section class="card">
      <h2>磁盘空间</h2>
      <p>开发目录所在磁盘还剩 {{ diskFree }} MB。</p>
      <p class="muted">{{ diskSuggest }}</p>
      <div class="row" style="margin-top: 12px">
        <button class="secondary" @click="cleanup">清理临时文件和缓存</button>
      </div>
      <p class="muted">{{ cleanupMessage }}</p>
    </section>
    <section class="card">
      <h2>陈景天记下的习惯</h2>
      <p class="muted">同一类要求出现两次及以上才会记下。你可以改说明或删除。这次另有要求时，以这次为准。</p>
      <p v-if="!habits.length" class="muted">还没有记下的习惯。</p>
      <div v-for="item in habits" :key="item.id" class="card">
        <div>{{ item.pattern }} · {{ item.count }} 次</div>
        <input v-model="item.note" />
        <div class="row" style="margin-top: 8px">
          <button class="secondary" @click="saveHabit(item)">保存说明</button>
          <button class="secondary" @click="removeHabit(item.id)">删除</button>
        </div>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../api/client";
import { setLanguage, t } from "../i18n";

const language = ref("zh-CN");
const costLimit = ref("");
const message = ref("");
const outputDir = ref("outputs/");
const outputDirResolved = ref("outputs/");
const defaultAspect = ref("16:9");
const defaultPlatforms = ref<string[]>(["16:9", "9:16", "1:1", "4:3", "3:4"]);
const allowedAspects = ref<string[]>(["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"]);
const trashRetentionDays = ref(30);
const trashCount = ref(0);
const checkingEnv = ref(false);
const envResult = ref<{
  ready?: boolean;
  node?: string;
  python?: string;
  ffmpeg?: string;
  git?: string;
  gpu?: string;
  gpu_detail?: string;
} | null>(null);
const backups = ref<{ name: string; bytes: number; created_at?: string; note?: string; kind?: string }[]>([]);
const backupNote = ref("");
const backupBusy = ref(false);
const backupMessage = ref("");
const fontItems = ref<
  { id: string; name: string; uses: string; license: string; installed: boolean; license_exists: boolean; license_file: string; license_text: string; notice_text: string }[]
>([]);
const habits = ref<{ id: number; pattern: string; count: number; note: string }[]>([]);
const agentAccount = ref("");
const agentMasked = ref("");
const keyMessage = ref("");
const diskFree = ref(0);
const diskSuggest = ref("");
const cleanupMessage = ref("");
const watermarks = ref<{ id: string; name: string; kind: string; text?: string }[]>([]);
const selected = ref("");
const textName = ref("");
const textValue = ref("");
const imageName = ref("");
const imageFile = ref<File | null>(null);
const watermarkMessage = ref("");

type SettingsData = {
  language?: string;
  watermark_text?: string;
  cost_limit?: number | null;
  output_dir?: string;
  output_dir_resolved?: string;
  default_aspect?: string;
  default_platforms?: string[];
  allowed_aspects?: string[];
  trash_retention_days?: number;
  trash_count?: number;
  agent_key?: { account?: string; key_masked?: string };
  disk?: { free_mb?: number; suggest?: string };
};

async function loadSettings() {
  const data = await api<SettingsData>("/api/settings");
  language.value = data.language === "en" || data.language === "en-US" ? "en" : "zh-CN";
  setLanguage(language.value);
  costLimit.value = data.cost_limit == null ? "" : String(data.cost_limit);
  outputDir.value = data.output_dir || "outputs";
  outputDirResolved.value = data.output_dir_resolved || "outputs/";
  allowedAspects.value = data.allowed_aspects || allowedAspects.value;
  defaultAspect.value = data.default_aspect || "16:9";
  defaultPlatforms.value = data.default_platforms?.length ? data.default_platforms : ["16:9", "9:16", "1:1", "4:3", "3:4"];
  trashRetentionDays.value = data.trash_retention_days ?? 30;
  trashCount.value = data.trash_count || 0;
  agentAccount.value = data.agent_key?.account || "local";
  agentMasked.value = data.agent_key?.key_masked || "";
  diskFree.value = data.disk?.free_mb || 0;
  diskSuggest.value = data.disk?.suggest || "";
}

function togglePlatform(item: string) {
  if (defaultPlatforms.value.includes(item)) {
    defaultPlatforms.value = defaultPlatforms.value.filter((value) => value !== item);
  } else {
    defaultPlatforms.value = [...defaultPlatforms.value, item];
  }
}

async function runEnvCheck() {
  checkingEnv.value = true;
  try {
    envResult.value = await api("/api/env");
  } catch (err) {
    envResult.value = null;
    message.value = err instanceof Error ? err.message : "环境检查没有完成";
  } finally {
    checkingEnv.value = false;
  }
}

async function loadBackups() {
  try {
    const data = await api<{ items: typeof backups.value }>("/api/backups");
    backups.value = data.items || [];
  } catch (err) {
    backupMessage.value = err instanceof Error ? err.message : "备份列表没有读出来";
  }
}

async function loadFonts() {
  try {
    const data = await api<{ items: typeof fontItems.value }>("/api/fonts");
    fontItems.value = data.items || [];
  } catch {
    fontItems.value = [];
  }
}

function fontUrl(item: { id: string; license_file: string; license_exists: boolean; license_text: string; notice_text: string }) {
  const text = `版权声明：\n${item.notice_text || "见许可证全文"}\n\n许可证全文：\n${item.license_text || "缺少许可证全文，请检查 assets/fonts/"}`
  return URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }))
}

async function createBackup() {
  backupBusy.value = true;
  backupMessage.value = "正在安排一键备份：会先关闭本机服务，打包完成后自动重启，请稍等片刻刷新页面。";
  try {
    const data = await api<{ scheduled?: boolean; note?: string }>("/api/backups", {
      method: "POST",
      body: JSON.stringify({ note: backupNote.value }),
    });
    backupMessage.value = data.note || "已开始一键备份。";
    backupNote.value = "";
  } catch (err) {
    backupMessage.value = err instanceof Error ? err.message : "备份没有开始";
  } finally {
    backupBusy.value = false;
  }
}

async function restoreBackup(name: string) {
  if (!window.confirm(`确认从「${name}」恢复吗？当前作品、数据库、水印和库文件会被这份备份替换，恢复前会自动留一份当前状态。`)) return;
  backupBusy.value = true;
  backupMessage.value = "正在安排恢复：会先关闭本机服务，恢复后自动重启，请稍等片刻刷新页面。";
  try {
    const data = await api<{ scheduled?: boolean; note?: string }>(`/api/backups/${encodeURIComponent(name)}/restore`, {
      method: "POST",
    });
    backupMessage.value = data.note || "已开始从备份恢复。";
  } catch (err) {
    backupMessage.value = err instanceof Error ? err.message : "恢复没有开始";
  } finally {
    backupBusy.value = false;
  }
}

async function loadWatermarks() {
  const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
    "/api/watermarks",
  );
  watermarks.value = data.items || [];
  selected.value = data.selected || "";
}

function readDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("水印图片读不出来"));
    reader.readAsDataURL(file);
  });
}

async function chooseWatermark(id: string) {
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      "/api/watermarks/select",
      { method: "POST", body: JSON.stringify({ id }) },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    watermarkMessage.value = id ? "已选定默认水印。" : "已取消默认水印。";
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : "水印没有选定";
  }
}

async function addTextWatermark() {
  if (!textValue.value.trim()) {
    watermarkMessage.value = "请填写水印文字。";
    return;
  }
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      "/api/watermarks",
      { method: "POST", body: JSON.stringify({ name: textName.value, kind: "text", text: textValue.value }) },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    textName.value = "";
    textValue.value = "";
    watermarkMessage.value = "已添加文字水印。";
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : "文字水印没有保存";
  }
}

function onImageFile(event: Event) {
  const input = event.target as HTMLInputElement;
  imageFile.value = input.files?.[0] || null;
}

async function addImageWatermark() {
  if (!imageFile.value) return;
  try {
    const dataUrl = await readDataUrl(imageFile.value);
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      "/api/watermarks",
      { method: "POST", body: JSON.stringify({ name: imageName.value, kind: "image", image: dataUrl }) },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    imageName.value = "";
    imageFile.value = null;
    watermarkMessage.value = "已添加图片水印。";
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : "图片水印没有保存";
  }
}

async function removeWatermark(id: string) {
  try {
    const data = await api<{ items: { id: string; name: string; kind: string; text?: string }[]; selected: string }>(
      `/api/watermarks/${id}`,
      { method: "DELETE" },
    );
    watermarks.value = data.items || [];
    selected.value = data.selected || "";
    watermarkMessage.value = "已删掉水印。";
  } catch (err) {
    watermarkMessage.value = err instanceof Error ? err.message : "水印没有删掉";
  }
}

onMounted(async () => {
  await loadSettings();
  await loadWatermarks();
  await loadBackups();
  await loadFonts();
  habits.value = await api("/api/habits");
});

async function saveHabit(item: { id: number; note: string }) {
  await api("/api/habits/" + item.id, { method: "POST", body: JSON.stringify({ note: item.note || "" }) });
  habits.value = await api("/api/habits");
}

async function removeHabit(id: number) {
  await api("/api/habits/" + id, { method: "DELETE" });
  habits.value = await api("/api/habits");
}

async function save() {
  const limit = costLimit.value.trim();
  try {
    const saved = await api<SettingsData>("/api/settings", {
      method: "POST",
      body: JSON.stringify({
        language: language.value,
        cost_limit: limit === "" ? null : Number(limit),
        output_dir: outputDir.value,
        default_aspect: defaultAspect.value,
        default_platforms: defaultPlatforms.value,
        trash_retention_days: Number(trashRetentionDays.value || 0),
      }),
    });
    outputDirResolved.value = saved.output_dir_resolved || outputDirResolved.value;
    outputDir.value = saved.output_dir || outputDir.value;
    trashCount.value = saved.trash_count || 0;
    setLanguage(language.value);
    message.value = "已保存。输出目录、默认画幅和平台规格、回收站保留时长已生效。水印在下面的水印管理里选定。";
  } catch (err) {
    message.value = err instanceof Error ? err.message : "设置没有保存";
  }
}

async function regenKey() {
  const data = await api<{ key_masked?: string; account?: string }>("/api/settings/agent-key", { method: "POST" });
  agentMasked.value = data.key_masked || "";
  agentAccount.value = data.account || agentAccount.value;
  keyMessage.value = "已重新生成。完整密钥在 config/agent.local.json，请自己保存，不要发到日志里。";
}

async function cleanup() {
  const data = await api<{ note?: string; disk?: { free_mb?: number } }>("/api/settings/cleanup-temp", { method: "POST" });
  cleanupMessage.value = data.note || "已清理临时文件和缓存。";
  if (data.disk?.free_mb != null) diskFree.value = data.disk.free_mb;
}
</script>
