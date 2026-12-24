<template>
  <div>
    <section class="card">
      <div class="banner">
        <div>现在在：{{ ws.stepText.value }}</div>
        <div>系统：{{ ws.project.value?.status }}</div>
        <div>你现在只需要：{{ ws.userNeed.value }}</div>
        <div>下一步：{{ ws.nextText.value }}</div>
      </div>
      <p v-if="ws.error.value" class="muted">{{ ws.error.value }}</p>
      <p v-if="ws.payload.value.last_error" class="muted">{{ ws.payload.value.last_error }}</p>
      <p v-if="ws.fallbackNote.value" class="muted">{{ ws.fallbackNote.value }}</p>
      <ul v-if="ws.riskNotes.value.length" class="muted">
        <li v-for="(note, index) in ws.riskNotes.value" :key="index">{{ note }}</li>
      </ul>
      <div class="row">
        <button @click="ws.oneClick" :disabled="ws.busy.value">一键生成</button>
        <button class="secondary" @click="$emit('open', 'capabilities')">自定义组合</button>
      </div>
      <p class="muted">一键生成接到原来的自动调度。确认剧本、确认预览、确认成片仍要你点头。看图校对和防翻车不能关。</p>
    </section>
    <section class="card">
      <h2>当前确认</h2>
      <p>剧本：{{ ws.workspace.value?.confirm.script ? "已确认" : "未确认" }}</p>
      <p>预览：{{ ws.workspace.value?.confirm.preview ? "已确认" : "未确认" }}</p>
      <p>成片：{{ ws.workspace.value?.confirm.film ? "已确认" : "未确认" }}</p>
      <p>三维：头部 {{ ws.workspace.value?.confirm.head ? "已确认" : "未确认" }} · 全身 {{ ws.workspace.value?.confirm.body ? "已确认" : "未确认" }}</p>
    </section>
    <section class="card">
      <h2>粗报价</h2>
      <p class="muted">{{ quote?.note || "读取中…" }}</p>
      <div v-if="quote">
        <p>目标时长：{{ quote.duration }} 秒；已写分镜：{{ quote.shot_count }} 个（合计 {{ quote.planned_seconds }} 秒）。</p>
        <p>已调用模型 {{ quote.calls }} 次；按已核对单价估算 {{ quote.known_yuan }} 元；价格待核对只记次数 {{ quote.unknown_calls }} 次。</p>
        <p class="muted">阶段：{{ quote.stage }}</p>
      </div>
      <div class="row">
        <button class="secondary" type="button" :disabled="busyQuote" @click="getCostSheet">导出费用清单</button>
        <a v-if="costUrl" :href="costUrl" target="_blank" class="muted">查看费用清单</a>
      </div>
      <p v-if="quoteNote" class="muted">{{ quoteNote }}</p>
    </section>
    <section class="card" v-if="jobInfo">
      <h2>接活信息</h2>
      <p class="muted">客户：{{ jobInfo.job.client || "未填" }} · 截止日期：{{ jobInfo.job.deadline || "未填" }} · 状态：{{ jobInfo.job.delivery_status }}</p>
      <p v-if="jobInfo.revision_rounds" class="muted">修改轮次：{{ jobInfo.revision_rounds }}<span v-if="jobInfo.job.agreed_revisions != null"> / 约定 {{ jobInfo.job.agreed_revisions }}</span></p>
      <p v-if="jobInfo.revision_warning" class="muted">{{ jobInfo.revision_warning }}</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref, watch } from "vue";
import { api } from "../../api/client";
import { useWorkspace } from "../../workspace/context";

defineEmits<{ open: [station: string] }>();
const ws = useWorkspace();

type Quote = {
  duration: number;
  shot_count: number;
  planned_seconds: number;
  calls: number;
  known_yuan: number;
  unknown_calls: number;
  stage: string;
  note: string;
};
const quote = ref<Quote | null>(null);
const jobInfo = ref<{ job: Record<string, any>; revision_rounds: number; revision_warning: string } | null>(null);
const busyQuote = ref(false);
const costUrl = ref("");
const quoteNote = ref("");

async function loadQuote() {
  if (!ws.projectId.value) return;
  try {
    quote.value = await api<Quote>(`/api/projects/${ws.projectId.value}/quote`);
  } catch {
    quote.value = null;
  }
  try {
    jobInfo.value = await api(`/api/projects/${ws.projectId.value}/job`);
  } catch {
    jobInfo.value = null;
  }
}

async function getCostSheet() {
  busyQuote.value = true;
  quoteNote.value = "";
  try {
    const data = await api<{ url: string }>(`/api/projects/${ws.projectId.value}/cost-sheet`, { method: "POST" });
    costUrl.value = data.url;
    quoteNote.value = "费用清单已导出。";
    await loadQuote();
  } catch (err) {
    quoteNote.value = err instanceof Error ? err.message : "费用清单没有导出";
  } finally {
    busyQuote.value = false;
  }
}

watch(() => ws.projectId.value, () => void loadQuote());
onMounted(() => void loadQuote());
</script>
