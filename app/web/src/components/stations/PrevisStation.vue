<template>
  <div>
    <section class="card">
      <h2>预演台</h2>
      <p class="muted">在这里查看白模搭景、走位和机位预演的接线情况。预演结果写入作品目录，和分镜同源。</p>
      <div class="banner">
        <div>本机 Blender：{{ previs.available ? "可用" : "未检测到" }}</div>
        <div v-if="previs.blender" class="muted">{{ previs.blender }}</div>
        <div v-if="previs.note">{{ previs.note }}</div>
      </div>
      <p class="muted"><strong>备用做法：</strong>{{ previs.fallback }}</p>
      <div class="row">
        <button type="button" :disabled="ws.busy.value" @click="save">把预演结果写入作品</button>
        <button class="secondary" type="button" :disabled="lineBusy" @click="submitBackground">后台预演（可并行）</button>
        <router-link class="btn secondary" :to="stationPath('character')">去三维资产台</router-link>
        <router-link class="btn secondary" :to="stationPath('storyboard')">去分镜台</router-link>
      </div>
      <p v-if="note" class="muted">{{ note }}</p>
      <p v-if="previs.saved" class="muted">已经写入 {{ previs.file }}，可在右侧本台产出看到。</p>
    </section>
    <section class="card">
      <h2>本作品镜头预演清单</h2>
      <p v-if="!previs.shots.length" class="muted">还没有分镜。分镜写好后，这里会列出每个镜头的时长、画面、运镜和走位。</p>
      <div v-for="shot in previs.shots" :key="shot.id" class="cue-row">
        <strong>{{ shot.id }} · {{ shot.duration }} 秒</strong>
        <div v-if="shot.frame_url || shot.frame" class="row" style="margin: 8px 0">
          <img :src="shot.frame_url || shot.frame" :alt="shot.id + ' 白模预演'" style="max-width: 240px; border-radius: 8px; background: #f4f1ea" />
          <span class="muted">{{ shot.frame_url ? "白模预演帧" : shot.frame }}</span>
        </div>
        <p>{{ shot.visual }}</p>
        <p v-if="shot.camera" class="muted">运镜：{{ shot.camera }}</p>
        <p class="muted">走位：{{ shot.blocking }}</p>
      </div>
      <div v-if="previs.blender_frames?.length" style="margin-top: 10px">
        <strong>Blender 三维白模帧</strong>
        <div class="row" style="margin-top: 6px">
          <img v-for="url in previs.blender_frames" :key="url" :src="url" alt="三维白模预演" style="max-width: 200px; border-radius: 8px" />
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute } from "vue-router";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const route = useRoute();
const note = ref("");
const lineBusy = ref(false);
const previs = computed(
  () =>
    ws.workspace.value?.previs || {
      available: false,
      blender: "",
      note: "预演信息还没有读出来。",
      fallback: "没有 Blender 时，改用二维定妆、连戏锁和分镜试看。",
      shots: [],
      saved: false,
      file: "预演.json",
    },
);

function stationPath(station: string) {
  return `/project/${route.params.id}/studio/${station}`;
}

async function save() {
  note.value = "";
  try {
    await ws.writePrevis();
    note.value = "预演结果已写入作品。";
  } catch (err) {
    note.value = err instanceof Error ? err.message : "预演结果没有写入作品";
  }
}

async function submitBackground() {
  lineBusy.value = true;
  note.value = "";
  try {
    await ws.submitLine("previs");
    note.value = "已在后台提交白模预演，进度在主工作台的「并行线路」里查看。";
  } catch (err) {
    note.value = err instanceof Error ? err.message : "后台预演没有提交";
  } finally {
    lineBusy.value = false;
  }
}
</script>
