<template>
  <div>
    <section class="card">
      <h2>剪辑时间线</h2>
      <p class="muted">画面、配音、字幕按镜头排在同一条时间线上。粗剪仍走原来的拼接接口。</p>
      <div class="timeline">
        <div class="track">
          <strong>画面</strong>
          <div class="track-row">
            <div v-for="shot in shots" :key="'p-' + shot.id" class="clip" :style="{ flexGrow: Number(shot.duration) || 1 }">
              {{ shot.id }} · {{ shot.duration }}秒
            </div>
          </div>
        </div>
        <div class="track">
          <strong>配音</strong>
          <div class="track-row">
            <div class="clip wide">{{ ws.payload.value.voice_locked ? "已锁定音色" : "尚未锁定音色" }}</div>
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
import { computed } from "vue";
import CutView from "../../views/CutView.vue";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const shots = computed(() => (ws.payload.value.storyboard || []) as { id: string; duration: number }[]);

function bindPlayer(el: unknown) {
  ws.filmPlayer.value = (el as HTMLVideoElement) || null;
}
</script>
