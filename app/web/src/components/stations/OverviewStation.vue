<template>
  <div>
    <section class="card">
      <div class="banner">
        <div>现在在：{{ ws.stepText.value }}</div>
        <div>系统：{{ ws.project.value?.status }}</div>
        <div>
          你现在只需要：
          <Tip :text="ws.nextText.value"><span>{{ ws.userNeed.value }}</span></Tip>
        </div>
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
        <p>目标时长：<NumberFlow :value="Number(quote.duration) || 0" /> 秒；已写分镜：<NumberFlow :value="Number(quote.shot_count) || 0" /> 个（合计 <NumberFlow :value="Number(quote.planned_seconds) || 0" :format="{ maximumFractionDigits: 1 }" /> 秒）。</p>
        <p>已调用模型 <NumberFlow :value="Number(quote.calls) || 0" /> 次；按已核对单价估算 <NumberFlow :value="Number(quote.known_yuan) || 0" :format="{ maximumFractionDigits: 2 }" /> 元；价格待核对只记次数 <NumberFlow :value="Number(quote.unknown_calls) || 0" /> 次。</p>
        <p class="muted">阶段：{{ quote.stage }}</p>
      </div>
      <div class="row">
        <button class="secondary" type="button" :disabled="busyQuote" @click="getCostSheet">导出费用清单</button>
        <a v-if="costUrl" :href="costUrl" target="_blank" class="muted">查看费用清单</a>
      </div>
      <p v-if="quoteNote" class="muted">{{ quoteNote }}</p>
    </section>
    <section class="card">
      <h2>并行线路</h2>
      <p class="muted">互不依赖的步骤（白模预演、3D 展示、多语言翻译、外语配音等）可以在后台并行。需要显卡的线路会按顺序排队，已做完的线路不影响其他线路。取消排队中的线路会直接取消；正在进行的线路会在当前镜头或当前步骤做完后停下。</p>
      <p v-if="!lines.length" class="muted">还没有后台线路。</p>
      <div v-for="line in lines" :key="line.id" class="cue-row">
        <div class="row" style="justify-content: space-between">
          <div>
            <strong>{{ line.label }}</strong>
            <span class="muted"> · {{ line.kind }} · {{ line.status }}<span v-if="line.status === '排队中' && line.queue_position">（显卡排队第 {{ line.queue_position }} 位）</span></span>
            <span v-if="line.status === '进行中'" class="spinner" style="margin-left: 6px" aria-label="进行中"></span>
            <span v-else-if="line.status === '排队中'" class="spinner-dots" style="margin-left: 6px" aria-label="排队中"><span></span><span></span><span></span></span>
            <div class="muted">{{ line.message || line.error || "" }}<span v-if="line.error"> · {{ line.error }}</span></div>
          </div>
          <div class="row">
            <span class="muted"><NumberFlow :value="Number(line.progress) || 0" />%</span>
            <button
              v-if="line.status === '排队中' || line.status === '进行中'"
              class="secondary"
              type="button"
              @click="cancelLine(line.id)"
            >
              取消
            </button>
          </div>
        </div>
        <div class="line-bar"><div class="line-bar-fill" :style="{ width: Math.max(2, line.progress) + '%' }"></div></div>
      </div>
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
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import NumberFlow from "@number-flow/vue";
import { api } from "../../api/client";
import { useWorkspace } from "../../workspace/context";
import Tip from "../Tip.vue";

defineEmits<{ open: [station: string] }>();
const ws = useWorkspace();
const lines = computed(() => ws.workspace.value?.lines || []);
let lineTimer: number | undefined;

async function cancelLine(id: string) {
  try {
    await ws.cancelLine(id);
  } catch (err) {
    quoteNote.value = err instanceof Error ? err.message : "这条线路没有取消";
  }
}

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
onMounted(() => {
  void loadQuote();
  void ws.refreshLines();
  lineTimer = window.setInterval(() => {
    const active = lines.value.some((line) => line.status === "排队中" || line.status === "进行中" || line.status === "取消中");
    if (active || lines.value.length) void ws.refreshLines();
  }, 2000);
});
onUnmounted(() => {
  if (lineTimer) window.clearInterval(lineTimer);
});
</script>
