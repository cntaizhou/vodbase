<template>
  <div>
    <section class="card">
      <h2>{{ t("project.styleLock") }}</h2>
      <p class="muted">{{ ws.styleLockText.value }}</p>
      <div v-if="!ws.payload.value.storyboard?.length">
        <label>{{ t("create.director") }}</label>
        <select v-model="ws.directorPreset.value">
          <option value="">{{ t("create.directorNone") }}</option>
          <option v-for="item in ws.directors.value" :key="item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <label>{{ t("create.borrow") }}</label>
        <select v-model="ws.directorBorrow.value">
          <option value="">{{ t("create.directorNone") }}</option>
          <option v-for="item in ws.directors.value" :key="'pb-' + item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <label>{{ t("create.borrowDim") }}</label>
        <select v-model="ws.borrowDim.value">
          <option value="">{{ t("create.directorNone") }}</option>
          <option v-for="item in ws.dims.value" :key="'pd-' + item" :value="item">{{ item }}</option>
        </select>
        <label>{{ t("create.light") }}</label>
        <select v-model="ws.lightPreset.value">
          <option value="">{{ t("create.baseline") }}</option>
          <option v-for="item in ws.lights.value" :key="'pl-' + item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <label>{{ t("create.aesthetic") }}</label>
        <select v-model="ws.aestheticPreset.value">
          <option value="">{{ t("create.baseline") }}</option>
          <option v-for="item in ws.aesthetics.value" :key="'pa-' + item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <button class="secondary" style="margin-top: 10px" @click="ws.saveDirectorLock" :disabled="ws.busy.value">{{ t("project.saveStyle") }}</button>
      </div>
      <p v-else class="muted">{{ t("project.styleFrozen") }}</p>
      <p class="muted">防翻车纪律全程开启，不能关闭。</p>
    </section>
    <section class="card" v-if="shots.length">
      <h2>逐镜拍摄标注</h2>
      <p class="muted">把当前导演预设、布光和美学写进单镜的机位、布光、镜头语言和调度记录。改动会保留上一版分镜。</p>
      <label>选择镜头</label>
      <select v-model="shotId">
        <option v-for="shot in shots" :key="shot.id" :value="shot.id">{{ shot.id }} · {{ String(shot.visual || "").slice(0, 24) }}</option>
      </select>
      <div v-if="current">
        <p class="muted">当前导演标注：{{ current.director_note || "还没有写入" }}<span v-if="current.director_source">（{{ current.director_source }}）</span></p>
        <p class="muted">机位/布光：{{ current.camera || "未写" }}　·　时长：{{ current.duration }} 秒</p>
      </div>
      <button style="margin-top: 10px" @click="apply" :disabled="ws.busy.value">为这一镜写导演预设</button>
      <p v-if="note" class="muted">{{ note }}</p>
    </section>
    <ArtStyleLibrary v-if="styleKinds.includes(String(ws.project.value?.kind || ''))" />
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";
import ArtStyleLibrary from "./ArtStyleLibrary.vue";

const ws = useWorkspace();
const styleKinds = ["anime", "graphic", "promo", "social"];
const shotId = ref("");
const note = ref("");
const shots = computed(() => (ws.payload.value.storyboard || []) as Record<string, any>[]);
const current = computed(() => shots.value.find((item) => item.id === shotId.value));

watch(
  shots,
  (list) => {
    if (list.length && !list.some((item) => item.id === shotId.value)) shotId.value = String(list[0].id);
  },
  { immediate: true },
);

async function apply() {
  if (!shotId.value) return;
  note.value = "";
  try {
    await ws.applyDirectorToShot(shotId.value);
    note.value = `已为镜头 ${shotId.value} 写入导演预设。`;
  } catch (err) {
    note.value = err instanceof Error ? err.message : "导演预设没有写到这一镜";
  }
}
</script>
