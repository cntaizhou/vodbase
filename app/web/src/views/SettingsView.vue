<template>
  <main class="page">
    <section class="card">
      <h1>{{ t("settings.title") }}</h1>
      <label>{{ t("settings.language") }}</label>
      <select v-model="language">
        <option value="zh-CN">{{ t("lang.zh") }}</option>
        <option value="en">{{ t("lang.en") }}</option>
      </select>
      <label>样片水印文字</label>
      <input v-model="watermark" placeholder="例如：样片 请勿外传" />
      <label style="margin-top: 12px">项目费用上限（元，可不填）</label>
      <input v-model="costLimit" placeholder="不填表示不设上限" />
      <div class="row" style="margin-top: 12px">
        <button @click="save">保存</button>
      </div>
      <p class="muted">{{ message }}</p>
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
const watermark = ref("");
const costLimit = ref("");
const message = ref("");
const habits = ref<{ id: number; pattern: string; count: number; note: string }[]>([]);
const agentAccount = ref("");
const agentMasked = ref("");
const keyMessage = ref("");
const diskFree = ref(0);
const diskSuggest = ref("");
const cleanupMessage = ref("");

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
  watermark.value = data.watermark_text || "";
  costLimit.value = data.cost_limit == null ? "" : String(data.cost_limit);
  agentAccount.value = data.agent_key?.account || "local";
  agentMasked.value = data.agent_key?.key_masked || "";
  diskFree.value = data.disk?.free_mb || 0;
  diskSuggest.value = data.disk?.suggest || "";
}

onMounted(async () => {
  await loadSettings();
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
      watermark_text: watermark.value,
      cost_limit: limit === "" ? null : Number(limit),
    }),
  });
  setLanguage(language.value);
  message.value = "已保存。导出样片时会使用这个水印。费用上限按当前账号生效。";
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
