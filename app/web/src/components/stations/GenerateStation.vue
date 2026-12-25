<template>
  <div>
    <section class="card" v-if="ws.payload.value.vision_note || ws.visionReviews.value.length">
      <h2>{{ t("gen.visionTitle") }}</h2>
      <p class="muted">{{ ws.payload.value.vision_note || t("gen.visionHint") }}</p>
      <div v-for="shot in ws.visionShots.value" :key="'shot-' + shot.shot_id" class="muted">
        <div>{{ t("sb.shot") }} {{ shot.shot_id }}: {{ shot.note || (shot.ok ? t("gen.visionPass") : t("gen.visionRemain")) }}</div>
        <div v-for="(issue, index) in shot.remaining || []" :key="shot.shot_id + '-' + index">
          {{ t("sb.remaining") }} {{ issue.detail || issue }}
        </div>
      </div>
      <div v-for="item in ws.visionReviews.value" :key="item.id" class="muted">
        {{ item.created_at }} · {{ t("sb.shot") }} {{ item.shot_id || t("gen.allShots") }} · {{ item.summary }}
        <span v-if="item.skipped"> · {{ t("gen.skipped") }}</span>
      </div>
    </section>
    <section class="card">
      <h2>{{ t("gen.finalTitle") }}</h2>
      <p v-if="!ws.payload.value.preview_confirmed" class="muted">{{ t("gen.needPreview") }}</p>
      <p>{{ t("gen.willGenerate", { n: ws.payload.value.generate_plan?.shot_count || ws.payload.value.storyboard?.length }) }}</p>
      <p>{{ t("gen.modelShots", { n: ws.payload.value.generate_plan?.model_shots ?? 0 }) }}</p>
      <t-button theme="primary" variant="base" @click="ws.generate" :disabled="ws.busy.value || !ws.payload.value.preview_confirmed">{{ t("gen.start") }}</t-button>
      <video v-if="ws.files.value.picture && !ws.files.value.film" :src="ws.files.value.picture" controls></video>
      <details style="margin-top: 12px">
        <summary>{{ t("gen.routes") }}</summary>
        <div v-for="shot in ws.payload.value.storyboard || []" :key="shot.id" class="muted">{{ shot.id }} · {{ t("gen.routeAssigned") }}</div>
        <div v-for="item in ws.workspace.value?.reserved || []" :key="item.id" class="muted">{{ item.name }} · {{ item.status }} · {{ item.note }}</div>
      </details>
    </section>
    <ArtStyleLibrary v-if="styleKinds.includes(String(ws.project.value?.kind || ''))" />
  </div>
</template>

<script setup lang="ts">
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";
import ArtStyleLibrary from "./ArtStyleLibrary.vue";

const ws = useWorkspace();
const styleKinds = ["anime", "graphic", "promo", "social"];
</script>
