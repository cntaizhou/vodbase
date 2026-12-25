<template>
  <div>
    <section class="card">
      <h2>分镜和试看</h2>
      <button v-if="ws.payload.value.script_confirmed && ws.characterReady.value && !ws.payload.value.storyboard?.length" @click="ws.makeStoryboard" :disabled="ws.busy.value">写出分镜</button>
      <p v-else-if="!ws.payload.value.script_confirmed" class="muted">确认剧本后才能写分镜。</p>
      <div v-if="ws.payload.value.storyboard?.length" class="card" style="padding: 12px">
        <h3>分镜列表</h3>
        <table>
          <thead>
            <tr><th>镜头</th><th>画面描述</th><th>时长</th><th>状态</th><th>校对结果</th></tr>
          </thead>
          <tbody>
            <tr
              v-for="shot in ws.payload.value.storyboard"
              :key="'row-' + shot.id"
              :style="shot.id === current?.id ? 'background:#e7efe9;cursor:pointer' : 'cursor:pointer'"
              @click="ws.selectedShot.value = shot.id"
            >
              <td>{{ shot.id }}</td>
              <td>{{ shot.visual }}</td>
              <td>{{ shot.duration }} 秒</td>
              <td>{{ ws.shotStatus(shot.id) }}</td>
              <td>{{ reviewFor(shot.id) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="ws.payload.value.storyboard?.length" class="storyboard-board">
        <aside class="board-col">
          <h3>角色与资产</h3>
          <img v-if="ws.files.value.character_look" :src="ws.files.value.character_look" alt="定妆" style="max-width: 100%; background: #f4f1ea" />
          <div v-for="item in ws.characterRenders.value" :key="item.url">
            <div class="muted">{{ item.name }}</div>
            <img :src="item.url" :alt="item.name" style="max-width: 100%; background: #f4f1ea" />
          </div>
          <div v-for="item in assets" :key="item.id" class="muted">{{ item.kind }} · {{ item.name }}</div>
          <p class="muted">连戏锁要点见视觉设定。</p>
        </aside>
        <section class="board-col" v-if="current">
          <h3>{{ current.id }}</h3>
          <p>{{ current.visual }}</p>
          <p class="muted">{{ current.duration }} 秒 · {{ ws.shotStatus(current.id) }}</p>
          <p class="muted" v-if="current.dialogue">对白或旁白：{{ current.dialogue }}</p>
          <p class="muted" v-if="current.subtitle">字幕：{{ current.subtitle }}</p>
          <p class="muted" v-if="current.camera">运镜：{{ current.camera }}</p>
          <p class="muted" v-if="current.director_note">导演预设：{{ current.director_note }}</p>
          <div style="margin-top: 8px">
            <label>上传实拍用于这一镜（视频文件）</label>
            <input type="file" accept="video/*" :disabled="liveBusy" @change="onLiveUpload($event, current.id)" />
            <p v-if="current.live_media" class="muted">这一镜使用上传的实拍：{{ current.live_media }}</p>
            <p v-if="liveNote" class="muted">{{ liveNote }}</p>
          </div>
          <div class="row" style="margin-top: 8px">
            <button class="secondary" type="button" :disabled="ws.busy.value" @click="applyDirector(current.id)">用导演预设润色本镜</button>
            <router-link class="btn secondary" :to="canvasPath(current.id)">在画布中看这一镜</router-link>
          </div>
          <p v-if="cooperationNote" class="muted">{{ cooperationNote }}</p>
          <div v-if="!ws.payload.value.preview_confirmed" style="margin-top: 8px">
            <label>{{ t("project.templateId") }}</label>
            <input v-model="ws.shotTemplate[current.id]" />
            <div class="row" style="margin-top: 8px">
              <button class="secondary" @click="ws.applyShotTemplate(current.id)" :disabled="ws.busy.value || !ws.shotTemplate[current.id]">{{ t("project.applyTemplate") }}</button>
              <button class="secondary" @click="ws.restoreShot(current.id)" :disabled="ws.busy.value">{{ t("project.restoreShot") }}</button>
            </div>
          </div>
          <div v-if="ws.payload.value.preview_confirmed" style="margin-top: 8px">
            <label>这一镜要改的画面</label>
            <input v-model="ws.redrawText[current.id]" placeholder="只写这一镜要改的地方" />
            <button class="secondary" @click="ws.redrawShot(current.id)" :disabled="ws.busy.value || !ws.redrawText[current.id]">局部改图</button>
          </div>
        </section>
        <aside class="board-col">
          <h3>试看与校对</h3>
          <img v-if="current && thumbs[current.id]" :src="thumbs[current.id]" :alt="current.id + ' 试看图'" style="max-width: 100%; border-radius: 8px; background: #f4f1ea; margin-bottom: 8px" />
          <video v-if="ws.files.value.preview" :src="ws.files.value.preview" controls></video>
          <p class="muted">{{ currentReview }}</p>
          <div v-if="currentReviewDetail?.remaining?.length" class="muted">
            <strong>剩下的问题原文：</strong>
            <div v-for="(issue, index) in currentReviewDetail.remaining" :key="'rm-' + index">{{ issue.detail || issue }}</div>
          </div>
          <button @click="ws.makePreview" :disabled="ws.busy.value">做出试看</button>
          <div class="row" v-if="ws.files.value.preview">
            <button @click="ws.confirmPreview" :disabled="ws.payload.value.preview_confirmed">确认预览</button>
          </div>
        </aside>
      </div>
      <div v-if="ws.payload.value.storyboard?.length" class="embla thumb-strip" ref="emblaRef">
        <div class="embla__container">
          <button
            v-for="shot in ws.payload.value.storyboard"
            :key="shot.id"
            type="button"
            class="thumb embla__slide"
            :class="{ active: shot.id === ws.selectedShot.value }"
            @click="ws.selectedShot.value = shot.id"
          >
            <img v-if="thumbs[shot.id]" :src="thumbs[shot.id]" :alt="shot.id" />
            <span>{{ shot.id }}</span>
            <span class="muted">{{ ws.shotStatus(shot.id) }}</span>
          </button>
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useRoute } from "vue-router";
import useEmblaCarousel from "embla-carousel-vue";
import { t } from "../../i18n";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const route = useRoute();
const [emblaRef] = useEmblaCarousel({ dragFree: true, containScroll: "trimSnaps" });
const cooperationNote = ref("");
const liveBusy = ref(false);
const liveNote = ref("");

async function onLiveUpload(event: Event, shotId: string) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  liveBusy.value = true;
  liveNote.value = "";
  try {
    await ws.uploadShotLive(shotId, file);
    liveNote.value = `实拍已用于镜头 ${shotId}。请重新做试看、确认预览并看成片确认。`;
  } catch (err) {
    liveNote.value = err instanceof Error ? err.message : "实拍没有用到这一镜";
  } finally {
    liveBusy.value = false;
    input.value = "";
  }
}

function canvasPath(shotId: string) {
  return `/project/${route.params.id}/studio/canvas?shot=${encodeURIComponent(shotId)}`;
}

async function applyDirector(shotId: string) {
  cooperationNote.value = "";
  try {
    await ws.applyDirectorToShot(shotId);
    cooperationNote.value = `已把导演预设写回镜头 ${shotId}。`;
  } catch (err) {
    cooperationNote.value = err instanceof Error ? err.message : "导演预设没有润色这一镜";
  }
}
const thumbs = computed(() => ws.workspace.value?.thumbs || {});
const assets = computed(() => ws.workspace.value?.assets || []);
const current = computed(() => {
  const shots = (ws.payload.value.storyboard || []) as Record<string, any>[];
  return shots.find((item) => item.id === ws.selectedShot.value) || shots[0];
});
const currentReviewDetail = computed(() => ws.visionShots.value.find((item) => item.shot_id === current.value?.id));
const currentReview = computed(() => {
  const shot = currentReviewDetail.value;
  return shot?.note || ws.payload.value.vision_note || "看图校对结果会显示在这里。";
});

function reviewFor(shotId: string) {
  const shot = ws.visionShots.value.find((item) => item.shot_id === shotId);
  if (!shot) return "待校对";
  if (shot.ok) return shot.note || "看图校对通过";
  const count = shot.remaining?.length || 0;
  return count ? `${shot.note || "还有问题"}（${count} 项）` : shot.note || "还有剩下的问题";
}
</script>
