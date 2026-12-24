<template>
  <main class="page">
    <section class="card">
      <h1>{{ t("settings.title") }}</h1>
      <label>{{ t("settings.language") }}</label>
      <select v-model="language">
        <option value="zh-CN">{{ t("lang.zh") }}</option>
        <option value="en">{{ t("lang.en") }}</option>
      </select>
      <label style="margin-top: 12px">项目费用上限（元，可不填）</label>
      <input v-model="costLimit" placeholder="不填表示不设上限" />
      <div class="row" style="margin-top: 12px">
        <button @click="save">保存</button>
      </div>
      <p class="muted">{{ message }}</p>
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
  agent_key?: { account?: string; key_masked?: string };
  disk?: { free_mb?: number; suggest?: string };
};

async function loadSettings() {
  const data = await api<SettingsData>("/api/settings");
  language.value = data.language === "en" || data.language === "en-US" ? "en" : "zh-CN";
  setLanguage(language.value);
  costLimit.value = data.cost_limit == null ? "" : String(data.cost_limit);
  agentAccount.value = data.agent_key?.account || "local";
  agentMasked.value = data.agent_key?.key_masked || "";
  diskFree.value = data.disk?.free_mb || 0;
  diskSuggest.value = data.disk?.suggest || "";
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
  await api("/api/settings", {
    method: "POST",
    body: JSON.stringify({
      language: language.value,
      cost_limit: limit === "" ? null : Number(limit),
    }),
  });
  setLanguage(language.value);
  message.value = "已保存。费用上限按当前账号生效。水印在下面的水印管理里选定。";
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
