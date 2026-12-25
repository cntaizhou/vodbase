<template>
  <div>
    <section class="card" v-if="ws.payload.value.vision_note || ws.visionReviews.value.length">
      <h2>看图校对</h2>
      <p class="muted">{{ ws.payload.value.vision_note || "校对记录可以查看，不要求你处理。" }}</p>
      <div v-for="shot in ws.visionShots.value" :key="'shot-' + shot.shot_id" class="muted">
        <div>镜头 {{ shot.shot_id }}：{{ shot.note || (shot.ok ? "看图校对通过。" : "还有剩下的问题。") }}</div>
        <div v-for="(issue, index) in shot.remaining || []" :key="shot.shot_id + '-' + index">
          剩下的问题原文：{{ issue.detail || issue }}
        </div>
      </div>
      <div v-for="item in ws.visionReviews.value" :key="item.id" class="muted">
        {{ item.created_at }} · 镜头 {{ item.shot_id || "全部" }} · {{ item.summary }}
        <span v-if="item.skipped"> · 没有做画面内容校对</span>
      </div>
    </section>
    <section class="card">
      <h2>正式生成</h2>
      <p v-if="!ws.payload.value.preview_confirmed" class="muted">确认预览后才正式生成。看图校对不能关闭。</p>
      <p>这次要生成 {{ ws.payload.value.generate_plan?.shot_count || ws.payload.value.storyboard?.length }} 个镜头。</p>
      <p>其中要调用模型的镜头：{{ ws.payload.value.generate_plan?.model_shots ?? 0 }} 个。档位：成片档。</p>
      <button @click="ws.generate" :disabled="ws.busy.value || !ws.payload.value.preview_confirmed">开始正式生成</button>
      <video v-if="ws.files.value.picture && !ws.files.value.film" :src="ws.files.value.picture" controls></video>
      <details style="margin-top: 12px">
        <summary>内部画面路线（默认收起）</summary>
        <div v-for="shot in ws.payload.value.storyboard || []" :key="shot.id" class="muted">{{ shot.id }} · 系统已指定路线</div>
        <div v-for="item in ws.workspace.value?.reserved || []" :key="item.id" class="muted">{{ item.name }} · {{ item.status }} · {{ item.note }}</div>
      </details>
    </section>
    <ArtStyleLibrary v-if="styleKinds.includes(String(ws.project.value?.kind || ''))" />
  </div>
</template>

<script setup lang="ts">
import { useWorkspace } from "../../workspace/context";
import ArtStyleLibrary from "./ArtStyleLibrary.vue";

const ws = useWorkspace();
const styleKinds = ["anime", "graphic", "promo", "social"];
</script>
