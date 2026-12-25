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
    <section class="card">
      <h2>去静音与响度整理</h2>
      <p class="muted">去静音按静音阈值 -35 dB、最短 0.6 秒、两侧各留 0.2 秒来剪掉停顿；响度整理按 -14 LUFS、真峰值 -1 dBTP 统一响度。处理前自动保留上一版；成片处理后要重新看成片并确认。</p>
      <div v-if="ws.payload.value.timeline_tools" class="muted">
        <div v-if="ws.payload.value.timeline_tools.desilence">上次去静音：{{ ws.payload.value.timeline_tools.desilence.updated_at }}（{{ ws.payload.value.timeline_tools.desilence.engine }}）</div>
        <div v-if="ws.payload.value.timeline_tools.loudness">上次响度整理：{{ ws.payload.value.timeline_tools.loudness.updated_at }}</div>
      </div>
      <p v-if="ws.payload.value.film_modified_note" class="muted">{{ ws.payload.value.film_modified_note }}</p>
      <div class="row">
        <button class="secondary" type="button" :disabled="ws.busy.value" @click="ws.removeSilence()">去静音</button>
        <button class="secondary" type="button" :disabled="ws.busy.value" @click="ws.normalizeLoudness()">响度整理</button>
      </div>
    </section>
    <section class="card">
      <h2>配乐与音效</h2>
      <p class="muted">配乐会循环并压低音量铺满成片；音效按设定时间放进成片。确认校对后重新烧进成片时会自动混入。可按音频格式 wav、mp3、m4a、ogg、aac、flac 上传。</p>
      <div v-if="ws.payload.value.bgm_sfx?.mixed" class="banner">最近一次成片已混入：配乐 {{ (ws.payload.value.bgm_sfx.bgm || []).join("、") || "无" }}；音效 {{ ws.payload.value.bgm_sfx.sfx || 0 }} 条。</div>
      <p v-else-if="ws.payload.value.bgm_sfx?.note" class="muted">{{ ws.payload.value.bgm_sfx.note }}</p>
      <h3>配乐</h3>
      <input type="file" accept="audio/*" :disabled="audioBusy" @change="onUpload($event, 'bgm')" />
      <p v-if="!bgmAssets.length" class="muted">还没有配乐。</p>
      <div v-for="item in bgmAssets" :key="'bgm-' + item.name" class="row" style="justify-content: space-between; margin: 6px 0">
        <audio :src="item.url" controls style="max-width: 260px" />
        <span class="muted">{{ item.name }} · {{ item.seconds }} 秒</span>
        <button class="secondary" type="button" :disabled="audioBusy" @click="remove(item.kind, item.name)">删掉</button>
      </div>
      <h3>音效</h3>
      <input type="file" accept="audio/*" :disabled="audioBusy" @change="onUpload($event, 'sfx')" />
      <p v-if="!sfxAssets.length" class="muted">还没有音效。</p>
      <div v-for="item in sfxAssets" :key="'sfx-' + item.name" class="row" style="margin: 6px 0">
        <span style="min-width: 160px">{{ item.name }}</span>
        <audio :src="item.url" controls style="max-width: 220px" />
        <span class="muted">放在第</span>
        <input v-model.number="sfxStarts[item.file]" type="number" min="0" step="0.1" style="width: 90px" />
        <span class="muted">秒</span>
        <button class="secondary" type="button" :disabled="audioBusy" @click="remove(item.kind, item.name)">删掉</button>
      </div>
      <div v-if="sfxAssets.length" class="row" style="margin-top: 8px">
        <button type="button" :disabled="audioBusy" @click="saveSfx">保存音效时间</button>
      </div>
      <p v-if="audioNote" class="muted">{{ audioNote }}</p>
    </section>
    <section class="card" v-if="ws.payload.value.needs_recut">
      <h2>重新粗剪</h2>
      <p class="muted">审阅后重做了镜头，要重新粗剪。时长或对白变了，还要重做字幕时间轴并再校对。没完成这些之前，不能确认成片。</p>
      <button @click="ws.recutFilm" :disabled="ws.busy.value">重新粗剪</button>
    </section>
    <section class="card" v-if="ws.files.value.film">
      <h2>看成片</h2>
      <video :ref="bindPlayer" :src="ws.files.value.film" controls></video>
      <div class="row" style="margin: 8px 0">
        <span class="muted">成片版本：</span>
        <select v-model="filmVersion" style="max-width: 180px">
          <option value="">未标注</option>
          <option value="粗剪">粗剪</option>
          <option value="导演版">导演版</option>
          <option value="交付版">交付版</option>
        </select>
        <button class="secondary" type="button" :disabled="ws.busy.value" @click="saveFilmVersion">标注成片版本</button>
        <span v-if="ws.payload.value.film_version" class="muted">当前：{{ ws.payload.value.film_version }}</span>
      </div>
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
import { computed, reactive, ref, watch } from "vue";
import CutView from "../../views/CutView.vue";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
type DraftShot = { id: string; duration: number; visual: string };
type AudioAsset = { kind: string; name: string; folder: string; file: string; seconds: number; url: string };

const audioBusy = ref(false);
const audioNote = ref("");
const filmVersion = ref("");
watch(
  () => ws.payload.value.film_version,
  (value) => {
    if (!filmVersion.value) filmVersion.value = String(value || "");
  },
  { immediate: true },
);
async function saveFilmVersion() {
  if (!filmVersion.value) return;
  await ws.setFilmVersion(filmVersion.value);
}
const sfxStarts = reactive<Record<string, number>>({});

const allAudio = computed<AudioAsset[]>(() => ws.workspace.value?.audio_assets?.items || []);
const bgmAssets = computed(() => allAudio.value.filter((item) => item.kind === "bgm"));
const sfxAssets = computed(() => allAudio.value.filter((item) => item.kind === "sfx"));

watch(
  () => ws.workspace.value?.audio_assets?.sfx,
  (list) => {
    for (const item of list || []) {
      if (sfxStarts[item.file] === undefined) sfxStarts[item.file] = Number(item.start) || 0;
    }
  },
  { immediate: true, deep: true },
);

function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("音频文件读不出来"));
    reader.readAsDataURL(file);
  });
}

async function onUpload(event: Event, kind: "bgm" | "sfx") {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  audioBusy.value = true;
  audioNote.value = "";
  try {
    const dataUrl = await readAsDataUrl(file);
    await ws.saveAudioAsset(kind, file.name, dataUrl);
    audioNote.value = `${kind === "bgm" ? "配乐" : "音效"}「${file.name}」已加入。`;
  } catch (err) {
    audioNote.value = err instanceof Error ? err.message : "音频没有保存";
  } finally {
    audioBusy.value = false;
    input.value = "";
  }
}

async function remove(kind: string, name: string) {
  audioBusy.value = true;
  audioNote.value = "";
  try {
    await ws.deleteAudioAsset(kind, name);
    audioNote.value = `已删掉「${name}」。`;
  } catch (err) {
    audioNote.value = err instanceof Error ? err.message : "音频没有删除";
  } finally {
    audioBusy.value = false;
  }
}

async function saveSfx() {
  audioBusy.value = true;
  audioNote.value = "";
  try {
    const items = sfxAssets.value.map((item) => ({ file: item.file, start: Number(sfxStarts[item.file]) || 0 }));
    await ws.saveSfxCues(items);
    audioNote.value = "音效时间已保存。重新烧进成片时会按这些时间混入。";
    await ws.loadWorkspace("timeline");
  } catch (err) {
    audioNote.value = err instanceof Error ? err.message : "音效时间没有保存";
  } finally {
    audioBusy.value = false;
  }
}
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
