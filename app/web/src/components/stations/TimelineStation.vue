<template>
  <div>
    <section class="card">
      <h2>剪辑时间线</h2>
      <p class="muted">画面、配音、字幕按镜头排在同一条时间线上。可以调整镜头顺序和单镜时长，保存后写回分镜；时长或顺序改了，要重新确认预览和成片。</p>
      <div class="timeline">
        <div class="track">
          <strong>画面</strong>
          <div class="track-row">
            <div v-for="shot in draft" :key="'p-' + shot.id" class="clip" :style="{ flexGrow: Number(shot.duration) || 1 }">
              {{ shot.id }} · {{ shot.duration }}秒
            </div>
          </div>
        </div>
        <div class="track">
          <strong>配音</strong>
          <div class="track-row">
            <div class="clip wide">{{ ws.payload.value.voice_locked ? "已锁定音色" : "尚未锁定音色" }}</div>
            <div class="clip wide" v-if="ws.payload.value.voice_done">正式配音已完成</div>
          </div>
        </div>
        <div class="track">
          <strong>字幕</strong>
          <div class="track-row">
            <div v-for="(cue, index) in ws.cueDraft.value" :key="'c-' + index" class="clip">{{ cue.text }}</div>
          </div>
        </div>
      </div>
      <audio v-if="ws.files.value.voice" :src="ws.files.value.voice" controls></audio>
      <div v-if="draft.length" style="margin-top: 14px">
        <h3>逐镜调整</h3>
        <div v-for="(shot, index) in draft" :key="'edit-' + shot.id" class="row" style="margin: 6px 0">
          <strong style="width: 60px">{{ shot.id }}</strong>
          <span class="muted" style="flex: 1; min-width: 120px">{{ shot.visual }}</span>
          <input v-model.number="shot.duration" type="number" min="0.5" step="0.1" style="width: 90px" />
          <span class="muted">秒</span>
          <button class="secondary" type="button" :disabled="index === 0 || saving" @click="move(index, -1)">前移</button>
          <button class="secondary" type="button" :disabled="index === draft.length - 1 || saving" @click="move(index, 1)">后移</button>
        </div>
        <div class="row">
          <button type="button" :disabled="saving || !changed" @click="save">{{ saving ? "保存中…" : "保存时间线" }}</button>
          <button class="secondary" type="button" :disabled="saving || !changed" @click="reset">还原</button>
          <span class="muted">总时长 {{ total }} 秒</span>
        </div>
        <p v-if="note" class="muted">{{ note }}</p>
      </div>
    </section>
    <section class="card" v-if="ws.payload.value.needs_recut">
      <h2>重新粗剪</h2>
      <p class="muted">审阅后重做了镜头，要重新粗剪。时长或对白变了，还要重做字幕时间轴并再校对。没完成这些之前，不能确认成片。</p>
      <button @click="ws.recutFilm" :disabled="ws.busy.value">重新粗剪</button>
    </section>
    <section class="card" v-if="ws.files.value.film">
      <h2>看成片</h2>
      <video :ref="bindPlayer" :src="ws.files.value.film" controls></video>
      <p class="muted">不满意就按时间码写修改意见。系统只重做被指出的镜头。录回的客户意见不会自动改稿。</p>
      <label>当前时间码（秒）</label>
      <input v-model.number="ws.noteTime.value" type="number" step="any" min="0" />
      <label>修改意见</label>
      <textarea v-model="ws.noteText.value" rows="3"></textarea>
      <div class="row" style="margin-top: 10px">
        <button class="secondary" @click="ws.useCurrentTime">用播放器当前时间</button>
        <button class="secondary" @click="ws.addReviewNote" :disabled="ws.busy.value || !ws.noteText.value.trim()">记下修改意见</button>
      </div>
      <div v-for="(item, index) in ws.reviewNotes.value" :key="index" class="muted">
        {{ item.time }} 秒{{ item.shot_id ? " · " + item.shot_id : "" }}：{{ item.text }}
      </div>
      <button v-if="ws.pendingReviewNotes.value.length && !ws.payload.value.existing_media" @click="ws.remakeNoted" :disabled="ws.busy.value">只重做被指出的镜头</button>
      <label>客户意见</label>
      <textarea v-model="ws.clientText.value" rows="2"></textarea>
      <button class="secondary" @click="ws.recordClientNote" :disabled="ws.busy.value || !ws.clientText.value.trim()">录回客户意见</button>
      <div v-for="(item, index) in ws.clientNotes.value" :key="'c' + index" class="muted">已录回，未自动改稿：{{ item.text }}</div>
      <button @click="ws.confirmFilm" :disabled="ws.payload.value.film_confirmed || !ws.payload.value.voice_locked || ws.payload.value.needs_recut || ws.payload.value.needs_reproofread">确认成片</button>
    </section>
    <section class="card">
      <h2>剪辑已有素材</h2>
      <p class="muted">这是时间线台的独立入口。导入后仍要确认成片。</p>
      <CutView />
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import CutView from "../../views/CutView.vue";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
type DraftShot = { id: string; duration: number; visual: string };
const draft = ref<DraftShot[]>([]);
const saving = ref(false);
const note = ref("");

function seed() {
  const shots = (ws.payload.value.storyboard || []) as Record<string, any>[];
  draft.value = shots.map((shot) => ({
    id: String(shot.id),
    duration: Number(shot.duration) || 2.4,
    visual: String(shot.visual || ""),
  }));
}

const changed = computed(() => {
  const shots = (ws.payload.value.storyboard || []) as Record<string, any>[];
  if (shots.length !== draft.value.length) return true;
  return draft.value.some((shot, index) => {
    const origin = shots[index];
    return String(origin.id) !== shot.id || Math.abs((Number(origin.duration) || 0) - Number(shot.duration)) > 0.001;
  });
});
const total = computed(() => draft.value.reduce((sum, shot) => sum + (Number(shot.duration) || 0), 0).toFixed(1));

function move(index: number, delta: number) {
  const target = index + delta;
  if (target < 0 || target >= draft.value.length) return;
  const next = [...draft.value];
  [next[index], next[target]] = [next[target], next[index]];
  draft.value = next;
}

function reset() {
  seed();
  note.value = "已还原到当前分镜。";
}

async function save() {
  saving.value = true;
  note.value = "";
  try {
    await ws.updateTimeline(draft.value.map((shot) => ({ id: shot.id, duration: Number(shot.duration) || 2.4 })));
    note.value = "时间线已保存。时长或顺序改动后，需要重新确认预览和成片。";
    seed();
  } catch (err) {
    note.value = err instanceof Error ? err.message : "时间线没有保存";
  } finally {
    saving.value = false;
  }
}

watch(
  () => ws.payload.value.storyboard,
  () => seed(),
  { immediate: true, deep: true },
);

function bindPlayer(el: unknown) {
  ws.filmPlayer.value = (el as HTMLVideoElement) || null;
}
</script>
