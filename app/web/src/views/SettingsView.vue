<template>
  <main class="page">
    <section class="card">
      <h1>设置</h1>
      <label>样片水印文字</label>
      <input v-model="watermark" placeholder="例如：样片 请勿外传" />
      <div class="row" style="margin-top: 12px">
        <button @click="save">保存</button>
      </div>
      <p class="muted">{{ message }}</p>
    </section>
  </main>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../api/client";

const watermark = ref("");
const message = ref("");

onMounted(async () => {
  const data = await api<{ watermark_text: string }>("/api/settings");
  watermark.value = data.watermark_text || "";
});

async function save() {
  await api("/api/settings", { method: "POST", body: JSON.stringify({ watermark_text: watermark.value }) });
  message.value = "已保存。导出样片时会使用这个水印。";
}
</script>
