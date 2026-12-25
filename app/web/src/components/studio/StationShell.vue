<template>
  <section class="station-shell">
    <header class="station-head">
      <div>
        <h1>{{ title }}</h1>
        <p class="muted">{{ hint }}</p>
      </div>
      <div class="row">
        <t-button variant="outline" @click="$emit('back')">{{ t("shell.back") }}</t-button>
        <t-button theme="primary" :disabled="!nextId" @click="$emit('next')">{{ t("shell.next") }} →</t-button>
      </div>
    </header>
    <div class="station-main">
      <slot />
    </div>
    <aside class="station-out">
      <div class="station-out-head">
        <h3>{{ t("shell.outputTitle") }}</h3>
        <p class="muted">{{ t("shell.outputHint") }}</p>
      </div>
      <div class="station-out-files">
        <template v-for="item in files" :key="item.name">
          <a
            v-if="item.exists && item.url"
            class="out-chip exists out-link"
            :href="item.url"
            target="_blank"
            rel="noreferrer"
            :title="t('shell.openFile') + ' ' + item.name"
          >
            <t-icon name="file" size="14px" />
            <strong>{{ item.name }}</strong>
            <em class="muted">{{ t("shell.exists") }} · {{ writerName(item.writer) }}</em>
          </a>
          <span v-else class="out-chip">
            <t-icon name="file" size="14px" />
            <strong>{{ item.name }}</strong>
            <em class="muted">{{ item.exists ? t("shell.exists") : t("shell.missing") }} · {{ writerName(item.writer) }}</em>
          </span>
        </template>
      </div>
      <slot name="confirm" />
    </aside>
  </section>
</template>

<script setup lang="ts">
import { t } from "../../i18n";

defineProps<{
  title: string;
  hint: string;
  nextId: string;
  files: { name: string; writer: string; exists: boolean; url?: string }[];
}>();
defineEmits<{ back: []; next: [] }>();

function writerName(writer: string) {
  const map: Record<string, string> = {
    "编剧台": "station.writer",
    "数字资产台 / 导演拍摄台": "station.assetsDirector",
    "分镜台": "station.storyboard",
    "分镜台 / 数字资产台": "station.storyboardAssets",
    "画面生成台": "station.generate",
    "预演台": "station.previs",
    "画布台": "station.canvas",
    "能力库": "station.capabilities",
    "主工作台": "station.home",
    "剪辑时间线台": "station.timeline",
  };
  const key = map[writer] || "";
  return key ? t(key) : writer;
}
</script>
