<template>
  <div>
    <section class="card">
      <h2>配音</h2>
      <p v-if="ws.voiceReason.value" class="muted">{{ ws.voiceReason.value }}</p>
      <p v-else class="muted">正式配音前先试听，再锁定音色。没锁定前，不开始正式配音。试听用确认稿里的旁白或对白。</p>
      <p v-if="ws.payload.value.voice_preview?.voice" class="muted">当前试听音色：{{ ws.payload.value.voice_preview.voice }}</p>
      <button @click="ws.listenVoice" :disabled="ws.busy.value || !ws.files.value.picture">试听配音</button>
      <audio v-if="ws.files.value.voice_preview" :src="ws.files.value.voice_preview" controls></audio>
      <div class="row" style="margin-top: 10px">
        <button @click="ws.lockVoice" :disabled="ws.busy.value || !ws.payload.value.voice_preview_done || ws.payload.value.voice_locked">锁定这个音色</button>
        <button @click="ws.makeVoice" :disabled="ws.busy.value || !ws.payload.value.voice_locked">正式配音</button>
      </div>
      <p v-if="ws.payload.value.voice_locked" class="muted">已锁定音色：{{ ws.payload.value.locked_voice?.name || ws.payload.value.voice_preview?.voice }}</p>
      <audio v-if="ws.files.value.voice" :src="ws.files.value.voice" controls></audio>
    </section>
    <section class="card">
      <h2>字幕校对</h2>
      <p class="muted">时间轴出来后，可以改字幕的字、时间和断句。确认校对前，不把字幕烧进画面。确认后才烧录，再看成片。</p>
      <p v-if="ws.payload.value.needs_reproofread" class="muted">审阅后重做了镜头，要重新粗剪并再校对字幕。</p>
      <button @click="ws.makeSubtitles" :disabled="ws.busy.value || !ws.payload.value.voice_locked">做出字幕时间轴</button>
      <div v-if="ws.cueDraft.value.length" class="cue-list">
        <div v-for="(cue, index) in ws.cueDraft.value" :key="index" class="cue-row">
          <label>第 {{ index + 1 }} 条 · 开始（秒）</label>
          <input v-model.number="cue.start" type="number" step="any" min="0" @input="ws.cueDirty.value = true" />
          <label>结束（秒）</label>
          <input v-model.number="cue.end" type="number" step="any" min="0" @input="ws.cueDirty.value = true" />
          <label>字幕文字，换行就是断句</label>
          <textarea v-model="cue.text" rows="2" @input="ws.cueDirty.value = true"></textarea>
        </div>
      </div>
      <div class="row" style="margin-top: 10px" v-if="ws.payload.value.subtitles_ready">
        <button class="secondary" @click="ws.saveProofread" :disabled="ws.busy.value">保存校对</button>
        <button @click="ws.confirmProofread" :disabled="ws.busy.value || ws.payload.value.proofread_done">确认校对</button>
      </div>
      <p v-if="ws.payload.value.proofread_done" class="muted">字幕已确认校对。{{ ws.payload.value.proofread_changed ? "校对后字幕和校对前不一致。" : "校对前后字幕一致。" }}</p>
      <button v-if="ws.payload.value.proofread_done" @click="ws.assembleFilm" :disabled="ws.busy.value || ws.payload.value.film_confirmed || !ws.payload.value.voice_locked || ws.payload.value.needs_recut">{{ ws.files.value.film ? "重新烧进成片" : "确认后烧进成片" }}</button>
      <p class="muted">多语言译制还在预留位置。本台可单独用来做配音和字幕校对。</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
</script>
