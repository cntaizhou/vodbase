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

const watermark = ref("");
const message = ref("");
const habits = ref<{ id: number; pattern: string; count: number; note: string }[]>([]);

onMounted(async () => {
  const data = await api<{ watermark_text: string }>("/api/settings");
  watermark.value = data.watermark_text || "";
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
  await api("/api/settings", { method: "POST", body: JSON.stringify({ watermark_text: watermark.value }) });
  message.value = "已保存。导出样片时会使用这个水印。";
}
</script>
