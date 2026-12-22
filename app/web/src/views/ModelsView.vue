<template>
  <main class="page">
    <section class="card">
      <h1>模型管理</h1>
      <p class="muted">预置服务商和 81 个模型。价格或调用 ID 待核对的会直接显示待核对。密钥只保存在本机。</p>
      <div class="row">
        <select v-model="provider">
          <option v-for="item in providers" :key="item.id" :value="item.id">{{ item.name }}</option>
        </select>
        <input v-model="key" type="password" placeholder="填写该服务商密钥" />
        <button @click="saveKey">保存密钥</button>
        <button class="secondary" @click="checkUnicom">检查联通文本和视频</button>
      </div>
      <p v-if="checkText" class="muted">{{ checkText }}</p>
    </section>
    <section class="card">
      <h2>服务商</h2>
      <table>
        <thead><tr><th>名称</th><th>地址</th><th>密钥</th></tr></thead>
        <tbody>
          <tr v-for="item in providers" :key="item.id">
            <td>{{ item.name }}</td>
            <td>{{ item.base_url }}</td>
            <td>{{ item.has_key ? item.keys_masked.join("，") : "未填写" }}</td>
          </tr>
        </tbody>
      </table>
    </section>
    <section class="card">
      <h2>模型</h2>
      <table>
        <thead>
          <tr><th>名称</th><th>服务商</th><th>能力</th><th>档位</th><th>原价</th><th>调用名</th></tr>
        </thead>
        <tbody>
          <tr v-for="item in models" :key="item.id">
            <td>{{ item.name }}</td>
            <td>{{ item.provider }}</td>
            <td>{{ item.capabilities.join("、") }}</td>
            <td>{{ item.tiers.join("、") }}</td>
            <td>{{ item.price }}</td>
            <td>{{ item.call_id || "待核对" }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../api/client";

type Provider = { id: string; name: string; base_url: string; has_key: boolean; keys_masked: string[] };
type Model = { id: string; name: string; provider: string; capabilities: string[]; tiers: string[]; price: string; call_id: string };

const providers = ref<Provider[]>([]);
const models = ref<Model[]>([]);
const provider = ref("unicom");
const key = ref("");
const checkText = ref("");

async function load() {
  const data = await api<{ providers: Provider[]; models: Model[] }>("/api/models");
  providers.value = data.providers;
  models.value = data.models;
}

async function saveKey() {
  await api("/api/models/key", { method: "POST", body: JSON.stringify({ provider: provider.value, key: key.value }) });
  key.value = "";
  await load();
}

async function checkUnicom() {
  const data = await api<{ text: { ok: boolean; reason?: string }; video: { ok: boolean; reason?: string } }>("/api/unicom/check", { method: "POST" });
  checkText.value = `文本：${data.text.ok ? "已调通" : data.text.reason}；视频：${data.video.ok ? "已提交任务" : data.video.reason}`;
}

onMounted(load);
</script>
