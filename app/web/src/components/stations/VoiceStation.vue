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
      <h3>本次使用的音色</h3>
      <div class="row">
        <select v-model="voicePicked" style="max-width: 260px">
          <option value="">默认音色</option>
          <option v-for="item in voiceItems" :key="item.name" :value="item.name">{{ item.name }}</option>
        </select>
        <button class="secondary" type="button" :disabled="savingVoice" @click="saveVoiceChoice">用这个音色</button>
        <span class="muted">试听和正式配音都按这里的音色；锁定后的音色才用于成片。</span>
      </div>
      <p v-if="voiceNote" class="muted">{{ voiceNote }}</p>
      <h3>本机音色库</h3>
      <p class="muted">放入 3 到 10 秒清晰人声，再填写这段参考人声里说的原文，就能作为克隆参考音色试听和配音。请使用你有权使用的人声。</p>
      <div v-for="item in voiceItems" :key="'v-' + item.name" class="row" style="justify-content: space-between; margin: 4px 0">
        <span>{{ item.name }} <span class="muted">（{{ (item.prompt_text || "").slice(0, 24) }}）</span></span>
        <button class="secondary" type="button" :disabled="voiceBusy" @click="removeVoice(item.name)">删掉</button>
      </div>
      <label>新音色名称</label>
      <input v-model="voiceName" placeholder="例如：温柔女声" />
      <label>参考人声原文</label>
      <input v-model="voicePrompt" placeholder="例如：这杯茶泡得刚刚好。" />
      <label>参考人声文件</label>
      <input type="file" accept="audio/wav,audio/mpeg,audio/*" :disabled="voiceBusy" @change="onVoiceFile" />
      <div class="row" style="margin-top: 8px">
        <button type="button" :disabled="voiceBusy || !voiceFile" @click="uploadVoice">{{ voiceBusy ? "上传中…" : "加入音色库" }}</button>
        <span v-if="voiceFile" class="muted">已选：{{ voiceFile.name }}</span>
      </div>
      <p v-if="voiceNote" class="muted">{{ voiceNote }}</p>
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
      <p class="muted">本台可单独用来做配音、字幕校对和多语言字幕翻译。</p>
    </section>
    <section class="card">
      <h2>多语言字幕</h2>
      <p class="muted">把校对后的字幕翻译成所选语言，另写单独的 SRT 字幕文件，不覆盖中文字幕。外语配音和克隆音色后面再接。</p>
      <div class="row" style="margin-bottom: 8px">
        <label v-for="(name, code) in languages" :key="code" class="row" style="margin: 0; width: auto">
          <input type="checkbox" style="width: auto" :checked="picked.includes(String(code))" @change="toggle(String(code))" />
          <span>{{ name }}（{{ code }}）</span>
        </label>
      </div>
      <div class="row">
        <button type="button" :disabled="translating || !picked.length || !ws.payload.value.subtitles_ready" @click="translate">
          {{ translating ? "翻译中…" : "翻译选中的语言" }}
        </button>
        <span v-if="!ws.payload.value.subtitles_ready" class="muted">先做出字幕时间轴并校对，再翻译。</span>
      </div>
      <p v-if="langNote" class="muted">{{ langNote }}</p>
      <div v-if="savedLangs.length">
        <h3>已译字幕</h3>
        <div v-for="item in savedLangs" :key="item.code" class="muted">
          {{ item.name }}（{{ item.code }}） · {{ item.count }} 条 · {{ item.file }} · {{ item.updated_at }}
        </div>
      </div>
      <h3>外语配音版</h3>
      <p class="muted">用本机 GPT-SoVITS 按已翻译的字幕逐句配成该语言，另写一条音轨并合成外语成片。当前只支持中文和英文配音；其他语言先出翻译字幕。句长放不下时加快语速，不截字、不拉长影片。</p>
      <p class="muted">外语正式配音前也要先试听并锁定该语言的配音；没锁定前不开始正式外语配音。</p>
      <div v-for="item in savedLangs" :key="'dub-' + item.code" class="cue-row">
        <label class="row" style="margin: 0; width: auto">
          <input type="checkbox" style="width: auto" :checked="dubPicked.includes(item.code)" @change="toggleDub(item.code)" />
          <span>
            <strong>{{ item.name }}（{{ item.code }}）</strong>
            <span class="muted">
              · {{ voicePreviewFor(item.code) ? (voiceLockedFor(item.code) ? "已锁定试听音色" : "已试听待锁定") : "未试听" }}
              <span v-if="voicePreviewFor(item.code)?.voice"> · 试听音色：{{ voicePreviewFor(item.code)?.voice }}</span>
            </span>
          </span>
        </label>
        <div class="row" style="margin-top: 6px">
          <audio v-if="previewUrlFor(item.code)" :src="previewUrlFor(item.code)" controls style="max-width: 260px" />
          <span v-if="voicePreviewFor(item.code)?.text" class="muted">试听句子：{{ voicePreviewFor(item.code)?.text }}</span>
        </div>
      </div>
      <div class="row">
        <button class="secondary" type="button" :disabled="dubbing || !dubPicked.length || !savedLangs.length" @click="previewDub">
          试听选中的语言
        </button>
        <button class="secondary" type="button" :disabled="dubbing || !dubPicked.length || !savedLangs.length" @click="lockDub">
          锁定试听的外语配音
        </button>
        <button type="button" :disabled="dubbing || !dubPicked.length || !savedLangs.length" @click="makeDub">
          {{ dubbing ? "配音中…" : "生成外语配音版" }}
        </button>
        <span v-if="!savedLangs.length" class="muted">先在上面翻译字幕，再试听和生成外语配音版。</span>
      </div>
      <p v-if="dubNote" class="muted">{{ dubNote }}</p>
      <div v-if="dubErrors.length">
        <div v-for="err in dubErrors" :key="'de-' + err.code" class="muted">{{ err.name }}：{{ err.message }}（其他语言和中文原版保留）</div>
      </div>
      <div v-if="dubbedLangs.length">
        <h3>已生成外语配音版</h3>
        <div v-for="item in dubbedLangs" :key="'dd-' + item.code" class="muted">
          {{ item.name }}（{{ item.code }}） · {{ item.cues }} 条 · {{ item.file }} · {{ item.updated_at }}
        </div>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api } from "../../api/client";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const languages = ref<Record<string, string>>({});
const voiceItems = ref<{ name: string; prompt_text?: string; file?: string }[]>([]);
const voicePicked = ref("");
const voiceName = ref("");
const voicePrompt = ref("");
const voiceFile = ref<File | null>(null);
const voiceBusy = ref(false);
const savingVoice = ref(false);
const voiceNote = ref("");
const picked = ref<string[]>([]);
const translating = ref(false);
const langNote = ref("");
const dubbing = ref(false);
const dubNote = ref("");
const dubPicked = ref<string[]>([]);

const dubbedLangs = computed<{ code: string; name: string; cues: number; file: string; updated_at: string }[]>(() => {
  const data = (ws.payload.value.multilang_dub || {}) as Record<string, any>;
  return Object.entries(data).map(([code, info]) => {
    const row = (info || {}) as Record<string, any>;
    return {
      code,
      name: String(row.name || code),
      cues: Number(row.cues || 0),
      file: String(row.file || ""),
      updated_at: String(row.updated_at || ""),
    };
  });
});

function toggleDub(code: string) {
  dubPicked.value = dubPicked.value.includes(code) ? dubPicked.value.filter((item) => item !== code) : [...dubPicked.value, code];
}

function voicePreviewFor(code: string) {
  const data = (ws.payload.value.multilang_voice_preview || {}) as Record<string, any>;
  return data[code] || null;
}

function voiceLockedFor(code: string) {
  const data = (ws.payload.value.multilang_voice_locked || {}) as Record<string, any>;
  return Boolean(data[code]);
}

function previewUrlFor(code: string) {
  const info = voicePreviewFor(code);
  if (!info) return "";
  const project = ws.project.value as (Record<string, any> | null);
  const account = String(project?.account || "local");
  const pid = String(project?.id || ws.projectId.value);
  const stamp = String(project?.updated_at || "").replace(/[ :]/g, "");
  return `/media/projects/${account}/${pid}/${String(info.file || "")}?t=${stamp}`;
}

const dubErrors = computed<{ code: string; name: string; message: string }[]>(() => {
  const merged = {
    ...((ws.payload.value.multilang_errors || {}) as Record<string, string>),
    ...((ws.payload.value.multilang_voice_errors || {}) as Record<string, string>),
    ...((ws.payload.value.multilang_dub_errors || {}) as Record<string, string>),
  };
  return Object.entries(merged).map(([code, message]) => ({
    code,
    name: languages.value[code] || code,
    message: String(message || ""),
  }));
});

async function previewDub() {
  dubbing.value = true;
  dubNote.value = "";
  try {
    await ws.previewMultilangDub(dubPicked.value);
    dubNote.value = "外语试听已配好。听过满意后点「锁定试听的外语配音」，再生成外语配音版。";
  } catch (err) {
    dubNote.value = err instanceof Error ? err.message : "外语试听没有配出来";
  } finally {
    dubbing.value = false;
  }
}

async function lockDub() {
  dubbing.value = true;
  dubNote.value = "";
  try {
    await ws.lockMultilangDub(dubPicked.value);
    dubNote.value = "已锁定这些语言的外语配音音色。现在可以生成外语配音版。";
  } catch (err) {
    dubNote.value = err instanceof Error ? err.message : "外语配音没有锁定";
  } finally {
    dubbing.value = false;
  }
}

async function makeDub() {
  dubbing.value = true;
  dubNote.value = "";
  try {
    await ws.dubMultilang(dubPicked.value);
    await ws.loadWorkspace("voice");
    const errors = (ws.payload.value.multilang_dub_errors || {}) as Record<string, string>;
    dubNote.value = Object.keys(errors).length
      ? "部分语言没有生成，其他语言和中文原版保留。"
      : "外语配音版已生成，文件在导出台输出目录的多语言文件夹里。";
  } catch (err) {
    dubNote.value = err instanceof Error ? err.message : "外语配音版没有生成";
  } finally {
    dubbing.value = false;
  }
}

const savedLangs = computed<{ code: string; name: string; count: number; file: string; updated_at: string }[]>(() => {
  const data = (ws.payload.value.multilang || {}) as Record<string, any>;
  return Object.entries(data).map(([code, info]) => {
    const row = (info || {}) as Record<string, any>;
    return {
      code,
      name: String(row.name || code),
      count: Number(row.count || 0),
      file: String(row.file || ""),
      updated_at: String(row.updated_at || ""),
    };
  });
});

function toggle(code: string) {
  picked.value = picked.value.includes(code) ? picked.value.filter((item) => item !== code) : [...picked.value, code];
}

async function translate() {
  translating.value = true;
  langNote.value = "";
  try {
    await ws.translateSubtitles(picked.value);
    langNote.value = "翻译完成，已写入单独的字幕文件。";
  } catch (err) {
    langNote.value = err instanceof Error ? err.message : "多语言字幕没有译出";
  } finally {
    translating.value = false;
  }
}

async function loadVoices() {
  const data = await api<{ items: { name: string; prompt_text?: string; file?: string }[] }>("/api/voices");
  voiceItems.value = data.items || [];
}

function onVoiceFile(event: Event) {
  const input = event.target as HTMLInputElement;
  voiceFile.value = input.files?.[0] || null;
}

function readDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("参考人声读不出来"));
    reader.readAsDataURL(file);
  });
}

async function uploadVoice() {
  if (!voiceFile.value) return;
  voiceBusy.value = true;
  voiceNote.value = "";
  try {
    const data = await readDataUrl(voiceFile.value);
    const res = await api<{ items: { name: string; prompt_text?: string; file?: string }[] }>("/api/voices", {
      method: "POST",
      body: JSON.stringify({ name: voiceName.value || voiceFile.value.name, prompt_text: voicePrompt.value, data }),
    });
    voiceItems.value = res.items || [];
    voiceNote.value = "参考人声已加入音色库。";
    voicePrompt.value = "";
    voiceName.value = "";
    voiceFile.value = null;
  } catch (err) {
    voiceNote.value = err instanceof Error ? err.message : "参考人声没有保存";
  } finally {
    voiceBusy.value = false;
  }
}

async function removeVoice(name: string) {
  voiceBusy.value = true;
  voiceNote.value = "";
  try {
    const res = await api<{ items: { name: string; prompt_text?: string; file?: string }[] }>(`/api/voices/${encodeURIComponent(name)}`, {
      method: "DELETE",
    });
    voiceItems.value = res.items || [];
    voiceNote.value = `已删掉音色「${name}」。`;
  } catch (err) {
    voiceNote.value = err instanceof Error ? err.message : "音色没有删除";
  } finally {
    voiceBusy.value = false;
  }
}

async function saveVoiceChoice() {
  savingVoice.value = true;
  voiceNote.value = "";
  try {
    const current = ws.workspace.value?.combo;
    const options = { ...(current?.options || {}), voice_name: voicePicked.value } as Record<string, unknown>;
    await ws.saveCombo(current?.enabled || [], current?.mode || "oneclick", current?.flow_name || "", options);
    voiceNote.value = voicePicked.value ? `本次配音改用「${voicePicked.value}」。` : "本次配音使用默认音色。";
  } catch (err) {
    voiceNote.value = err instanceof Error ? err.message : "音色选择没有保存";
  } finally {
    savingVoice.value = false;
  }
}

onMounted(async () => {
  const options = await api<{ languages: Record<string, string> }>("/api/workspace/options");
  languages.value = options.languages || {};
  const wanted = (ws.payload.value.languages_wanted || []) as string[];
  if (wanted.length) picked.value = wanted.filter((code) => code in languages.value);
  await loadVoices();
  voicePicked.value = String(((ws.workspace.value?.combo.options || {}) as Record<string, any>).voice_name || "");
});
</script>
