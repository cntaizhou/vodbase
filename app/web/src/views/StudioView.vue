<template>
  <div class="studio" v-if="projectId">
    <section class="card studio-head">
      <div class="studio-title-row">
        <div>
          <div class="studio-project-line">
            <span class="studio-project-name">{{ ws.project.value?.name || t("studio.work") }}</span>
            <span class="status-pill">{{ ws.project.value?.status || "" }}</span>
            <span class="status-pill">{{ currentStationCode }}</span>
          </div>
          <div class="studio-project-meta">{{ ws.stepText.value }}</div>
        </div>
        <div class="row" style="flex-wrap: wrap">
          <router-link class="btn secondary small" to="/">← {{ t("studio.home") }}</router-link>
          <t-button theme="danger" variant="outline" size="small" type="button" :disabled="deleting" @click="moveToTrash">{{ deleting ? t("common.loading") : t("studio.delete") }}</t-button>
        </div>
      </div>
      <StepBar :steps="steps" :current-station="station" @open="openStation" />
    </section>

    <div class="studio-grid">
      <aside class="card studio-side">
        <h3>{{ t("studio.tools") }}</h3>
        <p class="muted">{{ t("studio.toolsHint") }}</p>
        <StationNav :current="station" :stations="stations" @open="openStation" />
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
import { computed, defineAsyncComponent, provide, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import AgentChat from "../components/AgentChat.vue";
import StationNav from "../components/studio/StationNav.vue";
import StationShell from "../components/studio/StationShell.vue";
import StepBar from "../components/studio/StepBar.vue";
import { WORKSPACE_KEY } from "../workspace/context";
import { api } from "../api/client";
import { t } from "../i18n";
import { confirmDialog, toastError } from "../ui";
import { STATIONS, stationCode, stationName } from "../workspace/stations";
import { createProjectWorkspace } from "../workspace/useProjectWorkspace";

const route = useRoute();
const router = useRouter();
const projectId = computed(() => String(route.params.id || ""));
const ws = createProjectWorkspace(projectId);
provide(WORKSPACE_KEY, ws);

type NavStation = { id: string; code: string; name: string; next: string; group?: string };
const stations = computed<NavStation[]>(() => {
  const fromWorkspace = ws.workspace.value?.stations || [];
  return fromWorkspace.length ? fromWorkspace : (STATIONS as NavStation[]);
});
const station = computed(() => {
  const id = String(route.params.station || "home");
  return stations.value.some((item) => item.id === id) ? id : "home";
});

const stationComponents: Record<string, unknown> = {
  home: defineAsyncComponent(() => import("../components/stations/OverviewStation.vue")),
  writer: defineAsyncComponent(() => import("../components/stations/WriterStation.vue")),
  assets: defineAsyncComponent(() => import("../components/stations/AssetsStation.vue")),
  character: defineAsyncComponent(() => import("../components/stations/CharacterStation.vue")),
  previs: defineAsyncComponent(() => import("../components/stations/PrevisStation.vue")),
  storyboard: defineAsyncComponent(() => import("../components/stations/StoryboardStation.vue")),
  director: defineAsyncComponent(() => import("../components/stations/DirectorStation.vue")),
  canvas: defineAsyncComponent(() => import("../components/stations/CanvasStation.vue")),
  generate: defineAsyncComponent(() => import("../components/stations/GenerateStation.vue")),
  code: defineAsyncComponent(() => import("../components/stations/CodeAnimationStation.vue")),
  voice: defineAsyncComponent(() => import("../components/stations/VoiceStation.vue")),
  timeline: defineAsyncComponent(() => import("../components/stations/TimelineStation.vue")),
  export: defineAsyncComponent(() => import("../components/stations/ExportStation.vue")),
  publish: defineAsyncComponent(() => import("../components/stations/PostizStation.vue")),
  capabilities: defineAsyncComponent(() => import("../components/stations/CapabilitiesStation.vue")),
};
const currentComponent = computed(() => stationComponents[station.value] || stationComponents.home);
const steps = computed(() => ws.workspace.value?.steps || []);
const currentStation = computed(() => stations.value.find((item) => item.id === station.value));
const stationTitle = computed(() => currentStation.value?.name || stationName(station.value));
const nextId = computed(() => currentStation.value?.next || "");
const currentStationCode = computed(() => currentStation.value?.code || stationCode(station.value));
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
  const kind = String(ws.project.value?.kind || "");
  if (kind === "graphic" && station.value === "writer") return "海报或连环画的文案与脚本在这里写；确认后才进入画面预览。";
  if (kind === "graphic" && station.value === "storyboard") return "按文案或脚本排画面与分格；确认预览后再正式出图。";
  if (kind === "graphic" && station.value === "generate") return "确认预览后用成片档正式出图，再确认成图。";
  if (kind === "three" && station.value === "writer") return "资产说明在这里写；确认后才开始三维生成。";
  if (kind === "three" && station.value === "character") return "按资产说明生成并确认三维资产。";
  if (kind === "three" && station.value === "generate") return "查看 3D 成果并确认成片。";
  const value = t(key);
  if (value !== key) return value;
  return stationHints[station.value] || ws.userNeed.value || "";
});

const deleting = ref(false);

async function moveToTrash() {
  if (!projectId.value) return;
  if (!(await confirmDialog({ body: t("studio.deleteConfirm"), danger: true }))) return;
  deleting.value = true;
  try {
    await api(`/api/projects/${encodeURIComponent(projectId.value)}/trash`, { method: "POST" });
    await router.push("/");
  } catch (err) {
    toastError(err instanceof Error ? err.message : t("studio.deleteFailed"));
  } finally {
    deleting.value = false;
  }
}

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
watch(
  () => ws.workspace.value?.stations,
  (list) => {
    if (!list || !list.length) return;
    if (!list.some((item: NavStation) => item.id === station.value)) {
      router.replace(`/project/${projectId.value}/studio/home`).catch(() => undefined);
    }
  },
);
</script>
