<template>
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
</template>

<script setup lang="ts">
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
</script>
