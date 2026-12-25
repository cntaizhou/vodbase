<template>
  <div class="studio" v-if="projectId">
    <section class="card studio-head">
      <div class="studio-title-row">
        <div>
          <div class="studio-project-line">
            <span class="studio-project-name">{{ ws.project.value?.name || t("studio.work") }}</span>
            <span class="status-pill">{{ ws.project.value?.status || "" }}</span>
            <span class="status-pill">{{ stationCode(station) }}</span>
          </div>
          <div class="studio-project-meta">{{ ws.stepText.value }}</div>
        </div>
        <div class="row">
          <router-link class="btn secondary small" to="/">← {{ t("studio.home") }}</router-link>
        </div>
      </div>
      <StepBar :steps="steps" @open="openStation" />
    </section>

    <div class="studio-grid">
      <aside class="card studio-side">
        <h3>{{ t("studio.tools") }}</h3>
        <p class="muted">{{ t("studio.toolsHint") }}</p>
        <StationNav :current="station" @open="openStation" />
      </aside>

      <main class="studio-main">
        <StationShell
          v-if="station !== 'home'"
          :title="stationTitle"
          :hint="stationHint"
          :next-id="nextId"
          :files="handoffFiles"
          @back="openStation('home')"
          @next="sendToNext"
        >
          <component :is="currentComponent" @open="openStation" />
        </StationShell>
        <component :is="currentComponent" v-else @open="openStation" />
      </main>

      <aside class="studio-chat">
        <AgentChat :project-id="projectId" @updated="onChatUpdated" />
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, provide, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import AgentChat from "../components/AgentChat.vue";
import StationNav from "../components/studio/StationNav.vue";
import StationShell from "../components/studio/StationShell.vue";
import StepBar from "../components/studio/StepBar.vue";
import AssetsStation from "../components/stations/AssetsStation.vue";
import CanvasStation from "../components/stations/CanvasStation.vue";
import CapabilitiesStation from "../components/stations/CapabilitiesStation.vue";
import CharacterStation from "../components/stations/CharacterStation.vue";
import CodeAnimationStation from "../components/stations/CodeAnimationStation.vue";
import DirectorStation from "../components/stations/DirectorStation.vue";
import ExportStation from "../components/stations/ExportStation.vue";
import GenerateStation from "../components/stations/GenerateStation.vue";
import OverviewStation from "../components/stations/OverviewStation.vue";
import PostizStation from "../components/stations/PostizStation.vue";
import PrevisStation from "../components/stations/PrevisStation.vue";
import StoryboardStation from "../components/stations/StoryboardStation.vue";
import TimelineStation from "../components/stations/TimelineStation.vue";
import VoiceStation from "../components/stations/VoiceStation.vue";
import WriterStation from "../components/stations/WriterStation.vue";
import { WORKSPACE_KEY } from "../workspace/context";
import { t } from "../i18n";
import { STATIONS, nextStation, stationCode, stationName } from "../workspace/stations";
import { createProjectWorkspace } from "../workspace/useProjectWorkspace";

const route = useRoute();
const router = useRouter();
const projectId = computed(() => String(route.params.id || ""));
const station = computed(() => {
  const id = String(route.params.station || "home");
  return STATIONS.some((item) => item.id === id) ? id : "home";
});

const ws = createProjectWorkspace(projectId);
provide(WORKSPACE_KEY, ws);

const stationComponents: Record<string, unknown> = {
  home: OverviewStation,
  writer: WriterStation,
  assets: AssetsStation,
  character: CharacterStation,
  previs: PrevisStation,
  storyboard: StoryboardStation,
  director: DirectorStation,
  canvas: CanvasStation,
  generate: GenerateStation,
  code: CodeAnimationStation,
  voice: VoiceStation,
  timeline: TimelineStation,
  export: ExportStation,
  publish: PostizStation,
  capabilities: CapabilitiesStation,
};
const currentComponent = computed(() => stationComponents[station.value] || OverviewStation);
const steps = computed(() => ws.workspace.value?.steps || []);
const stationTitle = computed(() => stationName(station.value));
const nextId = computed(() => nextStation(station.value));
const handoffFiles = computed(() => ws.workspace.value?.handoff?.files || []);
const stationHints: Record<string, string> = {
  writer: "想法、结构、剧本都在这里写。确认剧本后才往下走。",
  assets: "角色、场景、道具、音色和风格模板从同一部作品读取。",
  character: "先做出定妆。能做三维时，先确认头部渲染图，再确认全身渲染图。",
  previs: "白模搭景、走位和机位预演。没有 Blender 时明确改用二维定妆、连戏锁和分镜试看。",
  storyboard: "左中右三栏加底部缩略图。分镜和试看写进同一份交接文件。",
  director: "在这里定导演、布光、美学预设。防翻车纪律全程开启。",
  canvas: "节点是能力和镜头，连线是引用关系。保存后和分镜同源。",
  generate: "确认预览后才正式生成。看图校对不能关闭。",
  code: "代码动画引擎：Motion Canvas、Three.js、Manim 和 WebGPU 着色器，可独立使用或与工序组合，统一走草稿抽帧检查、无头渲染和 ffmpeg 导出。",
  voice: "先试听再锁定音色，再正式配音和校对字幕。",
  timeline: "按镜头看画面、配音和字幕轨，粗剪和看成片都在这里。",
  export: "确认成片后才导出。剪映草稿是可选项，不代替成片交付。",
  capabilities: "勾选本作品要用的能力，保存为我的流程。质检和确认点不能关。",
};
const stationHint = computed(() => {
  const key = `hint.${station.value}`;
  const value = t(key);
  if (value !== key) return value;
  return stationHints[station.value] || ws.userNeed.value || "";
});

function openStation(id: string) {
  router.push(`/project/${projectId.value}/studio/${id}`).catch(() => undefined);
}

async function sendToNext() {
  const current = station.value;
  const target = nextId.value || "home";
  try {
    await ws.sendNext(current);
    await router.push(`/project/${projectId.value}/studio/${target}`);
    await ws.loadWorkspace(target);
  } catch (err) {
    ws.error.value = err instanceof Error ? err.message : t("studio.nextFailed");
  }
}

async function onChatUpdated() {
  await ws.load(true);
  await ws.loadWorkspace(station.value);
}

watch(
  station,
  (value) => {
    if (projectId.value) void ws.loadWorkspace(value);
  },
  { immediate: true },
);
</script>
