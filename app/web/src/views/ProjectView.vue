<template>
  <main class="page" v-if="project">
    <div class="banner" style="margin-bottom: 10px">
      <strong>{{ t("legacy.title") }}</strong>
      <div class="muted">{{ t("legacy.hint") }}</div>
      <router-link class="btn secondary" :to="'/project/' + String(route.params.id) + '/studio/home'">{{ t("studio.home") }}</router-link>
    </div>
    <AgentChat :project-id="String(route.params.id)" @updated="() => load(true)" />
    <section class="card" v-if="payload.vision_note || visionReviews.length">
      <h2>看图校对</h2>
      <p class="muted">{{ payload.vision_note || "校对记录可以查看，不要求你处理。" }}</p>
      <div v-for="shot in visionShots" :key="'shot-' + shot.shot_id" class="muted">
        <div>镜头 {{ shot.shot_id }}：{{ shot.note || (shot.ok ? "看图校对通过。" : "还有剩下的问题。") }}</div>
        <div v-for="(issue, index) in shot.remaining || []" :key="shot.shot_id + '-' + index">
          剩下的问题原文：{{ issue.detail || issue }}
        </div>
      </div>
      <div v-for="item in visionReviews" :key="item.id" class="muted">
        {{ item.created_at }} · 镜头 {{ item.shot_id || "全部" }} · {{ item.summary }}
        <span v-if="item.skipped"> · 没有做画面内容校对</span>
      </div>
    </section>
    <section class="card">
      <div class="banner">
        <div>现在在：{{ stepText }}</div>
        <div>系统：{{ project.status }}</div>
        <div>你现在只需要：{{ userNeed }}</div>
        <div>下一步：{{ nextText }}</div>
      </div>
      <p v-if="error" class="muted">{{ error }}</p>
      <p v-if="payload.last_error" class="muted">{{ payload.last_error }}</p>
      <p v-if="fallbackNote" class="muted">{{ fallbackNote }}</p>
      <ul v-if="riskNotes.length" class="muted">
        <li v-for="(note, index) in riskNotes" :key="index">{{ note }}</li>
      </ul>
    </section>

    <section class="card" v-if="payload.plan">
      <h2>看策划</h2>
      <pre class="plain">{{ payload.plan }}</pre>
    </section>

    <section class="card">
      <h2>{{ t("project.styleLock") }}</h2>
      <p class="muted">{{ styleLockText }}</p>
      <div v-if="!payload.storyboard?.length">
        <label>{{ t("create.director") }}</label>
        <select v-model="directorPreset">
          <option value="">{{ t("create.directorNone") }}</option>
          <option v-for="item in directors" :key="item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <label>{{ t("create.borrow") }}</label>
        <select v-model="directorBorrow">
          <option value="">{{ t("create.directorNone") }}</option>
          <option v-for="item in directors" :key="'pb-' + item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <label>{{ t("create.borrowDim") }}</label>
        <select v-model="borrowDim">
          <option value="">{{ t("create.directorNone") }}</option>
          <option v-for="item in dims" :key="'pd-' + item" :value="item">{{ item }}</option>
        </select>
        <label>{{ t("create.light") }}</label>
        <select v-model="lightPreset">
          <option value="">{{ t("create.baseline") }}</option>
          <option v-for="item in lights" :key="'pl-' + item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <label>{{ t("create.aesthetic") }}</label>
        <select v-model="aestheticPreset">
          <option value="">{{ t("create.baseline") }}</option>
          <option v-for="item in aesthetics" :key="'pa-' + item.id" :value="item.id">{{ item.nameZh }}</option>
        </select>
        <button class="secondary" style="margin-top: 10px" @click="saveDirectorLock" :disabled="busy">{{ t("project.saveStyle") }}</button>
      </div>
      <p v-else class="muted">{{ t("project.styleFrozen") }}</p>
    </section>

    <section class="card">
      <h2>确认剧本</h2>
      <button class="secondary" @click="saveAsTemplate" :disabled="busy">{{ t("project.saveTemplate") }}</button>
      <p v-if="!payload.script_confirmed && payload.script" class="muted">{{ scriptConfirmHint }}</p>
      <textarea v-model="script" rows="14" @input="dirty = true"></textarea>
      <p v-if="payload.spoken_seconds" class="muted">旁白和口播按真实配音对照：{{ payload.spoken_seconds }} 秒。目标时长 {{ payload.duration }} 秒。系统不编造语速。</p>
      <div class="row" style="margin-top: 10px">
        <button class="secondary" @click="saveScript">保存修改</button>
        <button class="secondary" @click="revert">退回上一版</button>
        <button @click="confirmScript" :disabled="payload.script_confirmed || !script.trim() || busy">确认剧本</button>
      </div>
    </section>

    <section class="card" v-if="payload.script_confirmed && !payload.existing_media && characterNeeded">
      <h2>角色定妆</h2>
      <p class="muted">先锁定角色外形。能做三维时，先看头部渲染图，再看全身渲染图。这些图只作后面生图和生视频的参考，不单独成为一条画面路线。</p>
      <p v-if="payload.character?.fallback_note" class="muted">{{ payload.character.fallback_note }}</p>
      <button v-if="!payload.character?.look_file" @click="makeLooks" :disabled="busy">做出角色定妆</button>
      <div v-if="files.character_look" style="margin-top: 10px">
        <div class="muted">定妆图</div>
        <img :src="files.character_look" alt="角色定妆" style="max-width: 240px; background: #f4f1ea" />
      </div>
      <div v-if="files.character_head && !payload.character?.head_confirmed" style="margin-top: 10px">
        <div class="muted">请先确认头部渲染图</div>
        <img :src="files.character_head" alt="头部渲染" style="max-width: 240px; background: #f4f1ea" />
        <div class="row" style="margin-top: 8px">
          <button @click="confirmHead" :disabled="busy">确认头部</button>
        </div>
      </div>
      <div v-if="payload.character?.head_confirmed && files.character_body && !payload.character?.body_confirmed" style="margin-top: 10px">
        <div class="muted">请再确认全身渲染图</div>
        <img :src="files.character_body" alt="全身渲染" style="max-width: 240px; background: #f4f1ea" />
        <div class="row" style="margin-top: 8px">
          <button @click="confirmBody" :disabled="busy">确认全身</button>
        </div>
      </div>
      <div v-if="characterRenders.length" class="row" style="margin-top: 10px; flex-wrap: wrap">
        <div v-for="item in characterRenders" :key="item.url" style="margin: 6px">
          <div class="muted">{{ item.name }}</div>
          <img :src="item.url" :alt="item.name" style="max-width: 140px; background: #f4f1ea" />
        </div>
      </div>
    </section>

    <section class="card" v-if="payload.script_confirmed && !payload.existing_media && characterReady">
      <h2>分镜和试看</h2>
      <button v-if="!payload.storyboard?.length" @click="makeStoryboard" :disabled="busy">写出分镜</button>
      <div v-if="payload.storyboard?.length">
        <div v-for="shot in payload.storyboard" :key="shot.id" class="card">
          <strong>{{ shot.id }}</strong> · {{ shot.visual }}
          <div class="muted">{{ shot.duration }} 秒 · {{ shotStatus(shot.id) }}</div>
          <div class="muted" v-if="shot.route">路线：{{ shot.route }}</div>
          <div v-if="!payload.preview_confirmed" style="margin-top: 8px">
            <label>{{ t("project.templateId") }}</label>
            <input v-model="shotTemplate[shot.id]" />
            <div class="row" style="margin-top: 8px">
              <button class="secondary" @click="applyShotTemplate(shot.id)" :disabled="busy || !shotTemplate[shot.id]">{{ t("project.applyTemplate") }}</button>
              <button class="secondary" @click="restoreShot(shot.id)" :disabled="busy">{{ t("project.restoreShot") }}</button>
            </div>
          </div>
          <div v-if="payload.preview_confirmed" style="margin-top: 8px">
            <label>这一镜要改的画面</label>
            <input v-model="redrawText[shot.id]" placeholder="只写这一镜要改的地方" />
            <button class="secondary" @click="redrawShot(shot.id)" :disabled="busy || !redrawText[shot.id]">局部改图</button>
          </div>
        </div>
        <button @click="makePreview" :disabled="busy">做出试看</button>
      </div>
      <video v-if="files.preview" :src="files.preview" controls></video>
      <div class="row" v-if="files.preview">
        <button @click="confirmPreview" :disabled="payload.preview_confirmed">确认预览</button>
      </div>
    </section>

    <section class="card" v-if="payload.preview_confirmed && !payload.existing_media">
      <h2>正式生成</h2>
      <p>这次要生成 {{ payload.generate_plan?.shot_count || payload.storyboard?.length }} 个镜头。</p>
      <p>其中要调用模型的镜头：{{ payload.generate_plan?.model_shots ?? 0 }} 个。档位：成片档。</p>
      <button @click="generate" :disabled="busy">开始正式生成</button>
      <video v-if="files.picture && !files.film" :src="files.picture" controls></video>
    </section>

    <section class="card" v-if="(files.picture || payload.voice_status) && !payload.existing_media">
      <h2>配音</h2>
      <p v-if="voiceReason" class="muted">{{ voiceReason }}</p>
      <p v-else class="muted">正式配音前先试听，再锁定音色。没锁定前，不开始正式配音。试听用确认稿里的旁白或对白。</p>
      <p v-if="payload.voice_preview?.voice" class="muted">当前试听音色：{{ payload.voice_preview.voice }}</p>
      <button @click="listenVoice" :disabled="busy || !files.picture">试听配音</button>
      <audio v-if="files.voice_preview" :src="files.voice_preview" controls></audio>
      <div class="row" style="margin-top: 10px">
        <button @click="lockVoice" :disabled="busy || !payload.voice_preview_done || payload.voice_locked">锁定这个音色</button>
        <button @click="makeVoice" :disabled="busy || !payload.voice_locked">正式配音</button>
      </div>
      <p v-if="payload.voice_locked" class="muted">已锁定音色：{{ payload.locked_voice?.name || payload.voice_preview?.voice }}</p>
      <audio v-if="files.voice" :src="files.voice" controls></audio>
    </section>

    <section class="card" v-if="payload.voice_done && !payload.existing_media">
      <h2>字幕校对</h2>
      <p class="muted">时间轴出来后，可以改字幕的字、时间和断句。确认校对前，不把字幕烧进画面。确认后才烧录，再看成片。</p>
      <p v-if="payload.needs_reproofread" class="muted">审阅后重做了镜头，要重新粗剪并再校对字幕。</p>
      <button @click="makeSubtitles" :disabled="busy || !payload.voice_locked">做出字幕时间轴</button>
      <div v-if="cueDraft.length" class="cue-list">
        <div v-for="(cue, index) in cueDraft" :key="index" class="cue-row">
          <label>第 {{ index + 1 }} 条 · 开始（秒）</label>
          <input v-model.number="cue.start" type="number" step="any" min="0" @input="cueDirty = true" />
          <label>结束（秒）</label>
          <input v-model.number="cue.end" type="number" step="any" min="0" @input="cueDirty = true" />
          <label>字幕文字，换行就是断句</label>
          <textarea v-model="cue.text" rows="2" @input="cueDirty = true"></textarea>
        </div>
      </div>
      <div class="row" style="margin-top: 10px" v-if="payload.subtitles_ready">
        <button class="secondary" @click="saveProofread" :disabled="busy">保存校对</button>
        <button @click="confirmProofread" :disabled="busy || payload.proofread_done">确认校对</button>
      </div>
      <p v-if="payload.proofread_done" class="muted">字幕已确认校对。{{ payload.proofread_changed ? "校对后字幕和校对前不一致。" : "校对前后字幕一致。" }}</p>
      <button v-if="payload.proofread_done" @click="assembleFilm" :disabled="busy || payload.film_confirmed || !payload.voice_locked || payload.needs_recut">{{ files.film ? "重新烧进成片" : "确认后烧进成片" }}</button>
    </section>

    <section class="card" v-if="payload.needs_recut">
      <h2>重新粗剪</h2>
      <p class="muted">审阅后重做了镜头，要重新粗剪。时长或对白变了，还要重做字幕时间轴并再校对。没完成这些之前，不能确认成片。</p>
      <button @click="recutFilm" :disabled="busy">重新粗剪</button>
    </section>

    <section class="card" v-if="files.film">
      <h2>看成片</h2>
      <video ref="filmPlayer" :src="files.film" controls></video>
      <p class="muted">不满意就按时间码写修改意见。系统只重做被指出的镜头。录回的客户意见不会自动改稿。</p>
      <label>当前时间码（秒）</label>
      <input v-model.number="noteTime" type="number" step="any" min="0" />
      <label>修改意见</label>
      <textarea v-model="noteText" rows="3"></textarea>
      <div class="row" style="margin-top: 10px">
        <button class="secondary" @click="useCurrentTime">用播放器当前时间</button>
        <button class="secondary" @click="addReviewNote" :disabled="busy || !noteText.trim()">记下修改意见</button>
      </div>
      <div v-for="(item, index) in reviewNotes" :key="index" class="muted">
        {{ item.time }} 秒{{ item.shot_id ? " · " + item.shot_id : "" }}：{{ item.text }}
      </div>
      <button v-if="pendingReviewNotes.length && !payload.existing_media" @click="remakeNoted" :disabled="busy">只重做被指出的镜头</button>
      <label>客户意见</label>
      <textarea v-model="clientText" rows="2"></textarea>
      <button class="secondary" @click="recordClientNote" :disabled="busy || !clientText.trim()">录回客户意见</button>
      <div v-for="(item, index) in clientNotes" :key="'c' + index" class="muted">已录回，未自动改稿：{{ item.text }}</div>
      <button @click="confirmFilm" :disabled="payload.film_confirmed || !payload.voice_locked || payload.needs_recut || payload.needs_reproofread">确认成片</button>
    </section>

    <section class="card" v-if="payload.film_confirmed">
      <h2>导出</h2>
      <label>水印文字</label>
      <input v-model="watermark" placeholder="给样片加上的水印" />
      <label class="row" style="margin-top: 10px">
        <input v-model="exportJianying" type="checkbox" />
        {{ t("project.jianyingAlso") }}
      </label>
      <p class="muted">{{ t("project.jianyingHint") }}</p>
      <div class="row" style="margin-top: 10px">
        <button @click="exportSample">导出样片</button>
        <button class="secondary" @click="exportFilm">导出成片</button>
      </div>
      <video v-if="files.sample" :src="files.sample" controls></video>
      <video v-if="files.export" :src="files.export" controls></video>
      <p class="muted" v-if="payload.watermark_reason">{{ payload.watermark_reason }}</p>
      <p v-if="payload.sample_file">样片：{{ payload.sample_file }}</p>
      <p v-if="payload.export_file">成片：{{ payload.export_file }}</p>
      <h3>{{ t("project.jianyingTitle") }}</h3>
      <p class="muted">{{ t("project.jianyingOptional") }}</p>
      <p class="muted">{{ t("project.jianyingWatermark") }}</p>
      <p class="muted" v-if="jianyingStatus.note">{{ jianyingStatus.note }}</p>
      <p class="muted" v-if="jianyingStatus.version">{{ t("project.jianyingVersion") }}{{ jianyingStatus.version }}</p>
      <div class="row">
        <button class="secondary" @click="exportJianyingDraft" :disabled="busy">{{ t("project.jianyingExport") }}</button>
        <button class="secondary" @click="installJianyingDraft" :disabled="busy || !payload.jianying_draft">{{ t("project.jianyingInstall") }}</button>
      </div>
      <p v-if="payload.jianying_draft?.dir">{{ t("project.jianyingDir") }}{{ payload.jianying_draft.dir }}</p>
      <p class="muted" v-if="payload.jianying_note">{{ payload.jianying_note }}</p>
      <p class="muted" v-if="payload.jianying_install_note">{{ payload.jianying_install_note }}</p>
      <p class="muted" v-if="payload.jianying_error">{{ payload.jianying_error }}</p>
      <p v-if="files.jianying_note">{{ t("project.jianyingNoteFile") }}{{ files.jianying_note }}</p>
      <h3>选定封面</h3>
      <label>封面时间（秒）</label>
      <input v-model.number="coverTime" type="number" step="any" min="0" />
      <label>封面文字，不填就用确认文案</label>
      <input v-model="coverTitle" />
      <button class="secondary" @click="pickCover" :disabled="busy">从成片选定封面</button>
      <img v-if="files.cover" :src="files.cover" alt="封面" style="max-width: 240px; margin-top: 10px" />
      <h3>交付文件</h3>
      <p class="muted">确认成片后，可以另外导出无字幕母带、分轨、单独字幕和封面。</p>
      <div class="row">
        <button class="secondary" @click="exportDeliver({ master: true })">导出无字幕母带</button>
        <button class="secondary" @click="exportDeliver({ stems: true })">导出分轨</button>
        <button class="secondary" @click="exportDeliver({ captions: true })">导出单独字幕</button>
        <button class="secondary" @click="exportDeliver({ cover: true })">导出封面</button>
      </div>
      <p v-if="files.master">无字幕母带：{{ files.master }}</p>
      <p v-if="files.voice_stem">旁白分轨：{{ files.voice_stem }}</p>
      <p v-if="files.picture_stem">画面分轨：{{ files.picture_stem }}</p>
      <p v-if="files.captions">单独字幕：{{ files.captions }}</p>
      <p v-if="files.cover_export">封面：{{ files.cover_export }}</p>
    </section>
  </main>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref } from "vue";
import { useRoute } from "vue-router";
import { api } from "../api/client";
import AgentChat from "../components/AgentChat.vue";
import { t } from "../i18n";

type Project = {
  id: string;
  kind?: string;
  status: string;
  step: string;
  payload: Record<string, unknown>;
  files: Record<string, string>;
  character_renders?: { name: string; url: string }[];
  voice_status?: { ready?: boolean; reason?: string };
  vision_reviews?: { id: number; created_at: string; shot_id: string; summary: string; skipped?: number }[];
  jianying_status?: { note?: string; version?: string; installed?: boolean; running?: boolean };
};

type NoteItem = { time?: number; text: string; shot_id?: string; applied?: boolean };

const route = useRoute();
const project = ref<Project | null>(null);
const script = ref("");
const error = ref("");
const busy = ref(false);
const watermark = ref("");
const dirty = ref(false);
const cueDirty = ref(false);
const cueDraft = ref<{ start: number; end: number; text: string }[]>([]);
const noteTime = ref(0);
const noteText = ref("");
const clientText = ref("");
const coverTime = ref(0);
const coverTitle = ref("");
const exportJianying = ref(false);
const redrawText = reactive<Record<string, string>>({});
const shotTemplate = reactive<Record<string, string>>({});
const filmPlayer = ref<HTMLVideoElement | null>(null);
let timer: number | undefined;

const payload = computed(() => (project.value?.payload || {}) as Record<string, any>);
const files = computed(() => project.value?.files || {});
const jianyingStatus = computed(() => project.value?.jianying_status || {});
const characterNeeded = computed(() => {
  if (payload.value.character?.needed) return true;
  if (payload.value.character?.mode === "skip") return false;
  if (["drama", "animation"].includes(String(project.value?.kind || ""))) return true;
  const text = `${payload.value.script || ""} ${payload.value.idea || ""}`;
  return ["人物", "角色", "女主", "男主", "女生", "男生"].some((word) => text.includes(word));
});
const characterReady = computed(() => {
  const info = payload.value.character || {};
  if (!characterNeeded.value) return true;
  if (info.mode === "2d" && info.look_file) return true;
  if (info.mode === "skip") return true;
  return Boolean(info.head_confirmed && info.body_confirmed);
});
const characterRenders = computed(() => (project.value?.character_renders || []) as { name: string; url: string }[]);

const stepText = computed(() => {
  const map: Record<string, string> = {
    input: "第 1 步，共 7 步：开始",
    script: "第 3 步，共 7 步：确认剧本",
    character: "确认剧本之后：角色定妆",
    storyboard: "第 4 步，共 7 步：看分镜和试看",
    preview: "第 4 步，共 7 步：看分镜和试看",
    generate: "第 5 步，共 7 步：正式生成",
    proofread: "第 5 步，共 7 步：校对字幕",
    film: "第 6 步，共 7 步：看成片",
    export: "第 7 步，共 7 步：导出",
  };
  return map[project.value?.step || ""] || project.value?.step || "";
});
const needsReconfirm = computed(() => (project.value?.status || "") === "待重新确认剧本");
const scriptConfirmHint = computed(() =>
  needsReconfirm.value ? "回改后要重新确认剧本。确认前不能正式生成。" : "请确认眼前这份剧本。确认前不能正式生成。"
);
const userNeed = computed(() => {
  if (!payload.value.script_confirmed) {
    if (!payload.value.script) return "看一遍剧本，可以改字，满意后点确认剧本";
    return needsReconfirm.value ? "回改后重新确认剧本" : "确认眼前这份剧本";
  }
  if (payload.value.needs_recut) return "重新粗剪，然后重做字幕并再校对";
  if (payload.value.needs_reproofread) return "重做字幕时间轴并再校对";
  if (payload.value.character?.head_ready && !payload.value.character?.head_confirmed && payload.value.character?.mode === "3d") return "先看头部渲染图，满意后点确认头部";
  if (payload.value.character?.body_ready && !payload.value.character?.body_confirmed && payload.value.character?.mode === "3d") return "再看全身渲染图，满意后点确认全身";
  if (characterNeeded.value && !characterReady.value) return "先做出角色定妆";
  if (!payload.value.storyboard?.length) return "角色参考已确认，可以写出分镜";
  if (!payload.value.preview_confirmed) return "看试看画面，满意后点确认预览";
  if (!files.value.picture && !payload.value.existing_media) return "开始正式生成画面";
  if (!payload.value.voice_preview_done && !payload.value.existing_media) return "先试听配音";
  if (!payload.value.voice_locked) return "试听满意后锁定音色";
  if (!payload.value.voice_done) return "锁定音色后开始正式配音";
  if (!payload.value.subtitles_ready && !payload.value.existing_media) return "做出字幕时间轴";
  if (!payload.value.proofread_done) return "校对字幕的字、时间和断句，确认后再烧录";
  if (!files.value.film) return "确认校对后把字幕烧进成片";
  if (!payload.value.film_confirmed) return "看成片，满意后点确认成片。不满意就按时间码写修改意见";
  return "选择水印并导出。需要时再导出母带、分轨、字幕和封面";
});
const nextText = computed(() => {
  if (!payload.value.script_confirmed) return "确认后才会写分镜，并且还不会正式生成";
  if (payload.value.needs_recut || payload.value.needs_reproofread) return "完成重剪和再校对之前，这次成片确认作废";
  if (payload.value.character?.mode === "3d" && !payload.value.character?.head_confirmed) return "确认头部后才做全身";
  if (payload.value.character?.mode === "3d" && !payload.value.character?.body_confirmed) return "确认全身后才写分镜和出镜头";
  if (!payload.value.storyboard?.length) return "写出分镜并做出试看";
  if (!payload.value.preview_confirmed) return "确认预览后才正式生成";
  if (!files.value.picture && !payload.value.existing_media) return "开始正式生成画面";
  if (!payload.value.voice_preview_done && !payload.value.existing_media) return "先试听配音";
  if (!payload.value.voice_locked) return "试听满意后锁定音色";
  if (!payload.value.voice_done) return "锁定音色后开始正式配音";
  if (!payload.value.subtitles_ready && !payload.value.existing_media) return "做出字幕时间轴";
  if (!payload.value.proofread_done) return "校对字幕的字、时间和断句，确认后再烧录";
  if (!files.value.film) return "确认校对后把字幕烧进成片";
  if (!payload.value.film_confirmed) return "确认成片后才能导出";
  return "可以导出样片或成片，也可以另出交付文件";
});
const voiceReason = computed(() => {
  const status = (project.value as Project | null)?.voice_status || payload.value.voice_status;
  return status && !status.ready ? String(status.reason || "") : "";
});
const subtitleCues = computed(() => payload.value.subtitles?.cues || []);
const riskNotes = computed(() => (payload.value.risk_notes || []) as string[]);
const reviewNotes = computed(() => (payload.value.review_notes || []) as NoteItem[]);
const pendingReviewNotes = computed(() => reviewNotes.value.filter((item) => item.shot_id && !item.applied));
const clientNotes = computed(() => (payload.value.client_notes || []) as NoteItem[]);
const visionReviews = computed(() => project.value?.vision_reviews || []);
const visionShots = computed(
  () =>
    (payload.value.vision_review?.shots || []) as {
      shot_id: string;
      ok?: boolean;
      note?: string;
      remaining?: { detail?: string }[];
    }[],
);

function syncCues() {
  cueDraft.value = (subtitleCues.value as { start: number; end: number; text: string }[]).map((cue) => ({
    start: Number(cue.start),
    end: Number(cue.end),
    text: String(cue.text || ""),
  }));
}
const fallbackNote = computed(() => {
  const note = payload.value.plan_model?.fallback_note || payload.value.script_model?.fallback_note;
  return note ? String(note) : "";
});
const directors = ref<{ id: string; nameZh: string }[]>([]);
const lights = ref<{ id: string; nameZh: string }[]>([]);
const aesthetics = ref<{ id: string; nameZh: string }[]>([]);
const dims = ref<string[]>([]);
const directorPreset = ref("");
const directorBorrow = ref("");
const borrowDim = ref("");
const lightPreset = ref("");
const aestheticPreset = ref("");
const styleLockText = computed(() => {
  const lock = (payload.value.director_lock || {}) as {
    source?: string;
    primary_name?: string;
    borrow_name?: string;
    borrow_dims?: string[];
    light_name?: string;
    aesthetic_name?: string;
    visible?: string;
  };
  if (!lock.primary_name && !lock.visible) return t("project.styleEmpty");
  const borrow = lock.borrow_name ? `；借用 ${lock.borrow_name} 的 ${(lock.borrow_dims || []).join("、")}` : "";
  return `${lock.source || ""} · ${lock.primary_name || ""}${borrow} · ${lock.light_name || ""} · ${lock.aesthetic_name || ""}。${lock.visible || ""}`;
});

function shotStatus(id: string) {
  const item = payload.value.shots?.[id];
  if (!item) return "待生成";
  const extra = item.error ? ` · ${item.error}` : "";
  const engine = item.engine ? ` · ${item.engine}` : "";
  return `${item.status} ${item.progress || 0}%${engine}${extra}`;
}

function useCurrentTime() {
  if (filmPlayer.value) {
    noteTime.value = Number(filmPlayer.value.currentTime || 0);
    coverTime.value = noteTime.value;
  }
}

async function load(keepScript = false) {
  project.value = await api<Project>("/api/projects/" + route.params.id);
  if (!keepScript || !dirty.value) {
    script.value = String(payload.value.script || "");
  }
  const lock = (payload.value.director_lock || {}) as Record<string, unknown>;
  if (!keepScript) {
    directorPreset.value = String(payload.value.director_preset || lock.primary || "");
    directorBorrow.value = String(payload.value.director_borrow || lock.borrow || "");
    const borrowDims = (payload.value.director_borrow_dims || lock.borrow_dims || []) as string[];
    borrowDim.value = borrowDims[0] || "";
    lightPreset.value = String(payload.value.light_preset || lock.light || "");
    aestheticPreset.value = String(payload.value.aesthetic_preset || lock.aesthetic || "");
  }
  if (!keepScript || !cueDirty.value) {
    syncCues();
  }
}

async function run(path: string, body?: unknown) {
  error.value = "";
  busy.value = true;
  try {
    project.value = await api<Project>(path, {
      method: "POST",
      body: body ? JSON.stringify(body) : undefined,
    });
    dirty.value = false;
    cueDirty.value = false;
    script.value = String(payload.value.script || script.value);
    syncCues();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "操作失败";
  } finally {
    busy.value = false;
  }
}

const saveScript = () => run(`/api/projects/${route.params.id}/script`, { text: script.value });
const revert = () => run(`/api/projects/${route.params.id}/revert`);
const confirmScript = () => run(`/api/projects/${route.params.id}/confirm-script`);
const makeLooks = () => run(`/api/projects/${route.params.id}/character-looks`);
const confirmHead = () => run(`/api/projects/${route.params.id}/confirm-character-head`);
const confirmBody = () => run(`/api/projects/${route.params.id}/confirm-character-body`);
const makeStoryboard = () => run(`/api/projects/${route.params.id}/storyboard`);
const makePreview = () => run(`/api/projects/${route.params.id}/preview`);
const confirmPreview = () => run(`/api/projects/${route.params.id}/confirm-preview`);
const generate = () => run(`/api/projects/${route.params.id}/generate`);
const listenVoice = () => run(`/api/projects/${route.params.id}/voice-preview`);
const lockVoice = () => run(`/api/projects/${route.params.id}/voice-lock`);
const makeVoice = () => run(`/api/projects/${route.params.id}/voice`);
const makeSubtitles = () => run(`/api/projects/${route.params.id}/subtitles`);
const saveProofread = () => run(`/api/projects/${route.params.id}/proofread`, { cues: cueDraft.value, confirmed: false });
const confirmProofread = () => run(`/api/projects/${route.params.id}/proofread`, { cues: cueDraft.value, confirmed: true });
const assembleFilm = () => run(`/api/projects/${route.params.id}/assemble`);
const confirmFilm = () => run(`/api/projects/${route.params.id}/confirm-film`);
const exportSample = () =>
  run(`/api/projects/${route.params.id}/export`, { sample: true, watermark_text: watermark.value, jianying: exportJianying.value });
const exportFilm = () =>
  run(`/api/projects/${route.params.id}/export`, { sample: false, watermark_text: "", jianying: exportJianying.value });
const exportJianyingDraft = () => run(`/api/projects/${route.params.id}/jianying-draft`);
const installJianyingDraft = () => run(`/api/projects/${route.params.id}/jianying-install`);
const addReviewNote = () => run(`/api/projects/${route.params.id}/review-note`, { time: noteTime.value, text: noteText.value }).then(() => {
  noteText.value = "";
});
const remakeNoted = () => run(`/api/projects/${route.params.id}/remake-notes`);
const recutFilm = () => run(`/api/projects/${route.params.id}/recut`);
const recordClientNote = () =>
  run(`/api/projects/${route.params.id}/client-note`, { text: clientText.value }).then(() => {
    clientText.value = "";
  });
const redrawShot = (shotId: string) =>
  run(`/api/projects/${route.params.id}/redraw`, { shot_id: shotId, text: redrawText[shotId] || "" }).then(() => {
    redrawText[shotId] = "";
  });
const applyShotTemplate = (shotId: string) =>
  run(`/api/projects/${route.params.id}/apply-template`, { shot_id: shotId, template_id: shotTemplate[shotId] || "" });
const restoreShot = (shotId: string) => run(`/api/projects/${route.params.id}/restore-shot`, { shot_id: shotId });
const saveDirectorLock = () =>
  run(`/api/projects/${route.params.id}/director-lock`, {
    director_preset: directorPreset.value,
    director_borrow: directorBorrow.value,
    director_borrow_dims: borrowDim.value ? [borrowDim.value] : [],
    light_preset: lightPreset.value,
    aesthetic_preset: aestheticPreset.value,
  });
const saveAsTemplate = () =>
  api("/api/templates/save", {
    method: "POST",
    body: JSON.stringify({ project_id: String(route.params.id) }),
  }).then(() => {
    error.value = "";
  }).catch((err) => {
    error.value = err instanceof Error ? err.message : "模板没有保存";
  });
const pickCover = () => run(`/api/projects/${route.params.id}/cover`, { time: coverTime.value, title: coverTitle.value });
const exportDeliver = (body: { master?: boolean; stems?: boolean; captions?: boolean; cover?: boolean }) =>
  run(`/api/projects/${route.params.id}/deliver`, body);

onMounted(async () => {
  const settings = await api<{ watermark_text: string }>("/api/settings");
  watermark.value = settings.watermark_text || "";
  const presets = await api<{
    directors: { id: string; nameZh: string }[];
    lights: { id: string; nameZh: string }[];
    aesthetics: { id: string; nameZh: string }[];
    dims: string[];
  }>("/api/presets");
  directors.value = presets.directors || [];
  lights.value = presets.lights || [];
  aesthetics.value = presets.aesthetics || [];
  dims.value = presets.dims || [];
  await load();
  timer = window.setInterval(() => {
    void load(true);
  }, 2000);
});
onUnmounted(() => {
  if (timer) window.clearInterval(timer);
});
</script>
