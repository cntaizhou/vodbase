import { computed, onMounted, onUnmounted, reactive, ref, watch, type Ref } from "vue";
import { api } from "../api/client";
import { t } from "../i18n";

export type Project = {
  id: string;
  kind?: string;
  name?: string;
  status: string;
  step: string;
  payload: Record<string, unknown>;
  files: Record<string, string>;
  account?: string;
  updated_at?: string;
  character_renders?: { name: string; url: string }[];
  voice_status?: { ready?: boolean; reason?: string };
  vision_reviews?: { id: number; created_at: string; shot_id: string; summary: string; skipped?: number }[];
  jianying_status?: { note?: string; version?: string; installed?: boolean; running?: boolean };
};

type NoteItem = { time?: number; text: string; shot_id?: string; applied?: boolean };

export type WorkspaceView = {
  project: Project;
  station: { id: string; name: string; next: string };
  stations: { id: string; code: string; name: string; next: string; group?: string }[];
  steps: { id: string; name: string; station: string; status: string }[];
  handoff: { files: { name: string; writer: string; exists: boolean }[] };
  assets: { id: string; kind: string; name: string; url: string; station: string }[];
  thumbs: Record<string, string>;
  canvas: { nodes: Record<string, unknown>[]; edges: Record<string, unknown>[] };
  combo: {
    mode: string;
    enabled: string[];
    user_selected?: string[];
    system_added?: string[];
    disabled?: string[];
    unavailable?: string[];
    options?: Record<string, any>;
    flow_id?: string;
    flow_name?: string;
  };
  flows: { id: string; name: string; enabled: string[]; model_overrides?: Record<string, { preview: string; final: string }> }[];
  model_overrides?: Record<string, { preview: string; final: string }>;
  cost_warning?: string;
  capabilities: { items: { id: string; name: string; can: string; status: string; limits?: string }[] };
  reserved: { id: string; name: string; status: string; note: string }[];
  previs?: {
    available: boolean;
    blender: string;
    note: string;
    fallback: string;
    shots: { id: string; duration: number; visual: string; camera: string; blocking: string; frame?: string; frame_url?: string }[];
    saved: boolean;
    file: string;
    blender_frames?: string[];
  };
  schedule?: { time: string; action: string; reason: string; station: string }[];
  units?: {
    enabled: boolean;
    unit_type?: string;
    mode?: string;
    index: number;
    count: number;
    whole_composed: boolean;
    whole_source: string;
    items: {
      id: string;
      index: number;
      label: string;
      status: string;
      confirmed: boolean;
      preview_confirmed: boolean;
      film_confirmed: boolean;
      has_preview: boolean;
      has_film: boolean;
      chars: number;
      error: string;
    }[];
  };
  lines?: {
    id: string;
    project_id: string;
    task: string;
    label: string;
    kind: string;
    status: string;
    progress: number;
    message: string;
    error: string;
    queue_position: number;
    created_at: string;
    started_at: string;
    finished_at: string;
  }[];
  three_showcase?: { subtype?: string; frames?: string[]; engine?: string; note?: string; updated_at?: string };
  model_showcase?: { frames?: string[]; engine?: string; model?: string; views?: string[]; note?: string; updated_at?: string };
  audio_assets?: { items: { kind: string; name: string; folder: string; file: string; seconds: number; url: string }[]; sfx: { file: string; start: number }[] };
  confirm: Record<string, boolean>;
  qc_locked: boolean;
  confirm_locked: boolean;
};

export function createProjectWorkspace(projectId: Ref<string>) {
  const project = ref<Project | null>(null);
  const workspace = ref<WorkspaceView | null>(null);
  const script = ref("");
  const error = ref("");
  const busy = ref(false);
  const watermark = ref("");
  const watermarkId = ref("");
  const filmWatermark = ref(false);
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
  const selectedShot = ref("");
  let timer: number | undefined;

  const payload = computed(() => (project.value?.payload || {}) as Record<string, any>);
  const files = computed(() => project.value?.files || {});
  const jianyingStatus = computed(() => project.value?.jianying_status || {});
  const kind = computed(() => String(project.value?.kind || "promo"));
  const subtype = computed(() => String(payload.value.subtype || ""));
  const isGraphic = computed(() => kind.value === "graphic");
  const isThree = computed(() => kind.value === "three");
  const scriptWord = computed(() => {
    if (isGraphic.value) return subtype.value === "连环画" ? "脚本" : "文案";
    if (isThree.value) return "资产说明";
    return "剧本";
  });
  const characterNeeded = computed(() => {
    if (isGraphic.value || kind.value === "promo" || kind.value === "social") return false;
    if (payload.value.character?.mode === "skip") return false;
    if (kind.value === "three") return subtype.value === "3D 角色" || Boolean(payload.value.character?.needed);
    if (["drama", "anime", "animation"].includes(kind.value)) return true;
    if (payload.value.character?.needed) return true;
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

  function stepLabel(item: { id: string; name: string }) {
    const key = `step.${item.id}`;
    const value = t(key);
    return value === key ? item.name : value;
  }
  const stepText = computed(() => {
    const list = workspace.value?.steps || [];
    if (list.length) {
      let index = list.findIndex((item) => item.status === "current" || item.status === "waiting");
      if (index < 0) {
        const lastDone = list.map((item) => item.status === "done").lastIndexOf(true);
        index = Math.min(lastDone + 1, list.length - 1);
      }
      if (payload.value.film_confirmed) index = list.length - 1;
      if (project.value?.status === "已确认成片" || project.value?.status === "已确认成图") index = list.length - 1;
      return `第 ${index + 1} 步，共 ${list.length} 步：${stepLabel(list[index])}`;
    }
    return kind.value === "graphic" ? "海报/连环画流程" : kind.value === "three" ? "立体内容流程" : "第 1 步，共 7 步：开始";
  });
  const needsReconfirm = computed(() => (project.value?.status || "") === "待重新确认剧本");
  const scriptConfirmHint = computed(() => {
    if (isGraphic.value || isThree.value) {
      return needsReconfirm.value
        ? `回改后要重新确认${scriptWord.value}。确认前不能正式生成。`
        : `请确认眼前这份${scriptWord.value}。确认前不能正式生成。`;
    }
    return needsReconfirm.value ? "回改后要重新确认剧本。确认前不能正式生成。" : "请确认眼前这份剧本。确认前不能正式生成。";
  });
  const userNeed = computed(() => {
    if (!payload.value.script_confirmed) {
      if (!payload.value.script) return `看一遍${scriptWord.value}，可以改字，满意后点确认${scriptWord.value}`;
      return needsReconfirm.value ? `回改后重新确认${scriptWord.value}` : `确认眼前这份${scriptWord.value}`;
    }
    if (isGraphic.value) {
      if (!payload.value.storyboard?.length) return "写出画面分镜并做出画面预览";
      if (!payload.value.preview_confirmed) return "看预览图，满意后点确认预览";
      if (!files.value.picture && !payload.value.poster_files) return "开始正式出图";
      if (!payload.value.film_confirmed) return "看成图，满意后点确认成图";
      return "到导出台导出成图；需要印刷时按尺寸导出印刷 PDF";
    }
    if (isThree.value) {
      if (payload.value.character?.head_ready && !payload.value.character?.head_confirmed && payload.value.character?.mode === "3d")
        return "先看头部渲染图，满意后点确认头部";
      if (payload.value.character?.body_ready && !payload.value.character?.body_confirmed && payload.value.character?.mode === "3d")
        return "再看全身渲染图，满意后点确认全身";
      if (!payload.value.three_showcase && !payload.value.model_showcase && !payload.value.film_confirmed) return "生成 3D 成果并查看预览";
      if (!payload.value.film_confirmed) return "查看 3D 成果，满意后点确认成片";
      return "到导出台导出三维资产和展示文件";
    }
    if (payload.value.needs_recut) return "重新粗剪，然后重做字幕并再校对";
    if (payload.value.needs_reproofread) return "重做字幕时间轴并再校对";
    if (payload.value.character?.head_ready && !payload.value.character?.head_confirmed && payload.value.character?.mode === "3d")
      return "先看头部渲染图，满意后点确认头部";
    if (payload.value.character?.body_ready && !payload.value.character?.body_confirmed && payload.value.character?.mode === "3d")
      return "再看全身渲染图，满意后点确认全身";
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
    if (!payload.value.script_confirmed) {
      if (isGraphic.value) return "确认文案或脚本后才会进入画面预览，并且还不会正式出图";
      if (isThree.value) return "确认资产说明后才会做三维生成";
      return "确认后才会写分镜，并且还不会正式生成";
    }
    if (isGraphic.value) {
      if (!payload.value.preview_confirmed) return "确认预览后才正式出图";
      if (!payload.value.film_confirmed) return "确认成图后才能导出";
      return "可以到导出台导出成图或印刷 PDF";
    }
    if (isThree.value) {
      if (!payload.value.film_confirmed) return "确认成片后才能导出";
      return "可以到导出台导出三维资产";
    }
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

  async function loadWorkspace(station = "home") {
    if (!projectId.value) return;
    workspace.value = await api<WorkspaceView>(`/api/projects/${projectId.value}/workspace?station=${station}`);
    project.value = workspace.value.project;
  }

  async function load(keepScript = false) {
    if (!projectId.value) return;
    project.value = await api<Project>("/api/projects/" + projectId.value);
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
    if (!keepScript) {
      const comboOptions = (payload.value.combo_options || {}) as Record<string, any>;
      if (comboOptions.jianying) exportJianying.value = true;
    }
    if (!selectedShot.value && payload.value.storyboard?.[0]?.id) {
      selectedShot.value = String(payload.value.storyboard[0].id);
    }
    try {
      await loadWorkspace();
    } catch {
      /* 共用数据层失败时仍保留原作品页接口 */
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
      await loadWorkspace();
    } catch (err) {
      error.value = err instanceof Error ? err.message : "操作失败";
    } finally {
      busy.value = false;
    }
  }

  const saveScript = () => run(`/api/projects/${projectId.value}/script`, { text: script.value });
  const revert = () => run(`/api/projects/${projectId.value}/revert`);
  const confirmScript = () => run(`/api/projects/${projectId.value}/confirm-script`);
  const makeLooks = () => run(`/api/projects/${projectId.value}/character-looks`);
  const confirmHead = () => run(`/api/projects/${projectId.value}/confirm-character-head`);
  const confirmBody = () => run(`/api/projects/${projectId.value}/confirm-character-body`);
  const makeStoryboard = () => run(`/api/projects/${projectId.value}/storyboard`);
  const makePreview = () => run(`/api/projects/${projectId.value}/preview`);
  const confirmPreview = () => run(`/api/projects/${projectId.value}/confirm-preview`);
  const generate = () => run(`/api/projects/${projectId.value}/generate`);
  const listenVoice = () => run(`/api/projects/${projectId.value}/voice-preview`);
  const lockVoice = () => run(`/api/projects/${projectId.value}/voice-lock`);
  const makeVoice = () => run(`/api/projects/${projectId.value}/voice`);
  const makeSubtitles = () => run(`/api/projects/${projectId.value}/subtitles`);
  const saveProofread = () => run(`/api/projects/${projectId.value}/proofread`, { cues: cueDraft.value, confirmed: false });
  const confirmProofread = () => run(`/api/projects/${projectId.value}/proofread`, { cues: cueDraft.value, confirmed: true });
  const assembleFilm = () => run(`/api/projects/${projectId.value}/assemble`);
  const confirmFilm = () => run(`/api/projects/${projectId.value}/confirm-film`);
  const exportSample = () =>
    run(`/api/projects/${projectId.value}/export`, {
      sample: true,
      watermark_text: watermark.value,
      watermark_id: watermarkId.value,
      jianying: exportJianying.value,
    });
  const exportFilm = () =>
    run(`/api/projects/${projectId.value}/export`, {
      sample: false,
      watermark_text: "",
      watermark_id: filmWatermark.value ? watermarkId.value : "",
      jianying: exportJianying.value,
    });
  const exportJianyingDraft = () => run(`/api/projects/${projectId.value}/jianying-draft`);
  const installJianyingDraft = () => run(`/api/projects/${projectId.value}/jianying-install`);
  const addReviewNote = () =>
    run(`/api/projects/${projectId.value}/review-note`, { time: noteTime.value, text: noteText.value }).then(() => {
      noteText.value = "";
    });
  const remakeNoted = () => run(`/api/projects/${projectId.value}/remake-notes`);
  const recutFilm = () => run(`/api/projects/${projectId.value}/recut`);
  const recordClientNote = () =>
    run(`/api/projects/${projectId.value}/client-note`, { text: clientText.value }).then(() => {
      clientText.value = "";
    });
  const redrawShot = (shotId: string) =>
    run(`/api/projects/${projectId.value}/redraw`, { shot_id: shotId, text: redrawText[shotId] || "" }).then(() => {
      redrawText[shotId] = "";
    });
  const applyShotTemplate = (shotId: string) =>
    run(`/api/projects/${projectId.value}/apply-template`, { shot_id: shotId, template_id: shotTemplate[shotId] || "" });
  const restoreShot = (shotId: string) => run(`/api/projects/${projectId.value}/restore-shot`, { shot_id: shotId });
  const saveDirectorLock = () =>
    run(`/api/projects/${projectId.value}/director-lock`, {
      director_preset: directorPreset.value,
      director_borrow: directorBorrow.value,
      director_borrow_dims: borrowDim.value ? [borrowDim.value] : [],
      light_preset: lightPreset.value,
      aesthetic_preset: aestheticPreset.value,
    });
  const saveAsTemplate = () =>
    api("/api/templates/save", {
      method: "POST",
      body: JSON.stringify({ project_id: String(projectId.value) }),
    })
      .then(() => {
        error.value = "";
      })
      .catch((err) => {
        error.value = err instanceof Error ? err.message : "模板没有保存";
      });
  const pickCover = () => run(`/api/projects/${projectId.value}/cover`, { time: coverTime.value, title: coverTitle.value });
  const exportDeliver = (body: { master?: boolean; stems?: boolean; captions?: boolean; cover?: boolean }) =>
    run(`/api/projects/${projectId.value}/deliver`, body);

  async function sendNext(station: string) {
    workspace.value = await api<WorkspaceView>(`/api/projects/${projectId.value}/workspace/send-next`, {
      method: "POST",
      body: JSON.stringify({ station }),
    });
    project.value = workspace.value.project;
  }

  async function oneClick() {
    busy.value = true;
    error.value = "";
    try {
      workspace.value = await api<WorkspaceView>(`/api/projects/${projectId.value}/one-click`, { method: "POST" });
      project.value = workspace.value.project;
      script.value = String(payload.value.script || script.value);
      await load(true);
      await loadWorkspace("home");
    } catch (err) {
      error.value = err instanceof Error ? err.message : "一键生成没有接上";
    } finally {
      busy.value = false;
    }
  }

  async function writePrevis() {
    workspace.value = await api<WorkspaceView>(`/api/projects/${projectId.value}/previs`, { method: "POST" });
    project.value = workspace.value.project;
  }

  async function threeD() {
    await run(`/api/projects/${projectId.value}/three-d`);
  }

  async function uploadLook(image: string) {
    await run(`/api/projects/${projectId.value}/character-look-upload`, { image });
  }

  async function applyDirectorToShot(shotId: string) {
    await run(`/api/projects/${projectId.value}/apply-director-shot`, { shot_id: shotId });
  }

  async function rerunCanvas(shotIds: string[], text: string) {
    const result = await api<{ ok: boolean; done: string[]; errors: string[] }>(`/api/projects/${projectId.value}/canvas/rerun`, {
      method: "POST",
      body: JSON.stringify({ shot_ids: shotIds, text }),
    });
    await load(true);
    await loadWorkspace("canvas");
    return result;
  }

  async function saveCombo(
    enabled: string[],
    mode = "custom",
    flowName = "",
    options: Record<string, unknown> = {},
    disabled: string[] = [],
  ) {
    workspace.value = await api<WorkspaceView>(`/api/projects/${projectId.value}/custom-combo`, {
      method: "POST",
      body: JSON.stringify({ mode, enabled, flow_name: flowName, options, disabled }),
    });
    project.value = workspace.value.project;
  }

  async function updateTimeline(shots: { id: string; duration: number }[]) {
    await run(`/api/projects/${projectId.value}/timeline`, { shots });
  }

  async function saveAssets(items: Record<string, unknown>[]) {
    return api(`/api/projects/${projectId.value}/assets`, {
      method: "POST",
      body: JSON.stringify({ items }),
    });
  }

  async function translateSubtitles(languages: string[]) {
    workspace.value = await api<WorkspaceView>(`/api/projects/${projectId.value}/multilang`, {
      method: "POST",
      body: JSON.stringify({ languages }),
    });
    project.value = workspace.value.project;
  }

  async function exportPlatforms(platforms: string[]) {
    return api(`/api/projects/${projectId.value}/platform-exports`, {
      method: "POST",
      body: JSON.stringify({ platforms }),
    });
  }

  async function canvasAssist(text: string) {
    return api<{ summary: string; nodes: Record<string, unknown>[]; edges: Record<string, unknown>[] }>(
      `/api/projects/${projectId.value}/canvas/assist`,
      { method: "POST", body: JSON.stringify({ text }) },
    );
  }

  async function canvasAssistApply(nodes: Record<string, unknown>[], edges: Record<string, unknown>[]) {
    return api(`/api/projects/${projectId.value}/canvas/assist/apply`, {
      method: "POST",
      body: JSON.stringify({ nodes, edges }),
    });
  }

  async function relayoutMultilangText(languages: string[]) {
    const data = await api<{ workspace: WorkspaceView }>(`/api/projects/${projectId.value}/multilang-onscreen`, {
      method: "POST",
      body: JSON.stringify({ languages }),
    });
    workspace.value = data.workspace;
    project.value = data.workspace.project;
    return data;
  }

  async function dubMultilang(languages: string[]) {
    const result = await api<{ multilang_dub: Record<string, unknown>; errors?: Record<string, string> }>(
      `/api/projects/${projectId.value}/multilang-dub`,
      { method: "POST", body: JSON.stringify({ languages }) },
    );
    await load(true);
    await loadWorkspace("voice");
    return result;
  }

  async function saveAudioAsset(kind: string, name: string, data: string) {
    await api(`/api/projects/${projectId.value}/audio-assets`, {
      method: "POST",
      body: JSON.stringify({ kind, name, data }),
    });
    await load(true);
    await loadWorkspace("timeline");
  }

  async function deleteAudioAsset(kind: string, name: string) {
    await api(`/api/projects/${projectId.value}/audio-assets/${kind}/${encodeURIComponent(name)}`, { method: "DELETE" });
    await load(true);
    await loadWorkspace("timeline");
  }

  async function saveSfxCues(items: { file: string; start: number }[]) {
    await api(`/api/projects/${projectId.value}/sfx-cues`, {
      method: "POST",
      body: JSON.stringify({ items }),
    });
    await load(true);
    await loadWorkspace("timeline");
  }

  async function previewMultilangDub(languages: string[]) {
    const data = await api<{ workspace: WorkspaceView }>(`/api/projects/${projectId.value}/multilang-dub-preview`, {
      method: "POST",
      body: JSON.stringify({ languages }),
    });
    workspace.value = data.workspace;
    project.value = data.workspace.project;
    return data;
  }

  async function lockMultilangDub(languages: string[]) {
    const data = await api<{ workspace: WorkspaceView }>(`/api/projects/${projectId.value}/multilang-dub-lock`, {
      method: "POST",
      body: JSON.stringify({ languages }),
    });
    workspace.value = data.workspace;
    project.value = data.workspace.project;
    return data;
  }

  async function submitLine(task: string, languages: string[] = []) {
    const data = await api<{ line: unknown; lines: WorkspaceView["lines"] }>(`/api/projects/${projectId.value}/lines`, {
      method: "POST",
      body: JSON.stringify({ task, languages }),
    });
    if (workspace.value) workspace.value = { ...workspace.value, lines: data.lines || [] };
    return data;
  }

  async function cancelLine(lineId: string) {
    const data = await api<{ lines: WorkspaceView["lines"] }>(`/api/lines/${lineId}/cancel`, { method: "POST" });
    if (workspace.value) workspace.value = { ...workspace.value, lines: data.lines || [] };
    return data;
  }

  async function refreshLines() {
    if (!projectId.value) return;
    try {
      const data = await api<{ lines: WorkspaceView["lines"] }>(`/api/projects/${projectId.value}/lines`);
      if (workspace.value) workspace.value = { ...workspace.value, lines: data.lines || [] };
    } catch {
      /* 线路状态刷新失败不挡住页面 */
    }
  }

  async function switchUnit(index: number) {
    await run(`/api/projects/${projectId.value}/units/switch`, { index });
  }

  async function nextUnit() {
    await run(`/api/projects/${projectId.value}/units/next`);
  }

  async function prevUnit() {
    await run(`/api/projects/${projectId.value}/units/prev`);
  }

  async function updateUnitCount(count: number) {
    await run(`/api/projects/${projectId.value}/units/count`, { count });
  }

  async function saveIntake(body: Record<string, unknown>) {
    await run(`/api/projects/${projectId.value}/intake`, body);
  }

  async function loadChapter(index: number) {
    await run(`/api/projects/${projectId.value}/chapters/load`, { index });
  }

  async function exportTables() {
    return api<{ files: Record<string, string> }>(`/api/projects/${projectId.value}/tables/export`, { method: "POST" });
  }

  async function exportPrintPdf() {
    const info = await api<Record<string, unknown>>(`/api/projects/${projectId.value}/print-pdf`, { method: "POST" });
    await load(true);
    await loadWorkspace("export");
    return info;
  }

  const removeSilence = () => run(`/api/projects/${projectId.value}/timeline/desilence`);
  const normalizeLoudness = () => run(`/api/projects/${projectId.value}/timeline/loudness`);

  async function analyzeNovel(chapterRange = "") {
    const data = await api<{ analysis: Record<string, unknown>; project: Project }>(`/api/projects/${projectId.value}/novel-analysis`, {
      method: "POST",
      body: JSON.stringify({ text: chapterRange }),
    });
    project.value = data.project;
    await loadWorkspace("writer");
    return data;
  }

  async function uploadShotLive(shotId: string, file: File) {
    const body = new FormData();
    body.append("file", file);
    const res = await fetch(`/api/projects/${projectId.value}/shots/${encodeURIComponent(shotId)}/live-media`, {
      method: "POST",
      body,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(String(data.detail || "实拍没有用到这一镜"));
    project.value = data as Project;
    await loadWorkspace("storyboard");
  }

  async function generateShotLemo(shotId: string, mode: "preview" | "final", style = "") {
    busy.value = true;
    error.value = "";
    try {
      await api(`/api/projects/${projectId.value}/shots/${encodeURIComponent(shotId)}/lemo`, {
        method: "POST",
        body: JSON.stringify({ mode, style }),
      });
    } catch (err) {
      error.value = err instanceof Error ? err.message : "Lemo 风格化没有成功";
      throw err;
    } finally {
      busy.value = false;
    }
    await load(true);
    await loadWorkspace("generate");
  }

  async function generateShotCinetic(shotId: string, mode: "preview" | "final" = "preview") {
    busy.value = true;
    error.value = "";
    try {
      await api(`/api/projects/${projectId.value}/shots/${encodeURIComponent(shotId)}/cinetic`, {
        method: "POST",
        body: JSON.stringify({ mode }),
      });
    } catch (err) {
      error.value = err instanceof Error ? err.message : "Cinetic 文字动效没有成功";
      throw err;
    } finally {
      busy.value = false;
    }
    await load(true);
    await loadWorkspace("generate");
  }

  async function exportPromoSpecs(source: string, aspects: string[]) {
    busy.value = true;
    error.value = "";
    try {
      const result = await api(`/api/projects/${projectId.value}/promo-specs`, {
        method: "POST",
        body: JSON.stringify({ source, aspects }),
      });
      await load(true);
      await loadWorkspace("export");
      return result;
    } catch (err) {
      error.value = err instanceof Error ? err.message : "宣发规格没有导出";
      throw err;
    } finally {
      busy.value = false;
    }
  }

  async function generateBgm(mood: string, engine: "ace-step" | "local" = "ace-step") {
    busy.value = true;
    error.value = "";
    try {
      const result = await api(`/api/projects/${projectId.value}/bgm/generate`, {
        method: "POST",
        body: JSON.stringify({ mood, engine }),
      });
      await load(true);
      await loadWorkspace("timeline");
      return result;
    } catch (err) {
      error.value = err instanceof Error ? err.message : "配乐没有生成";
      throw err;
    } finally {
      busy.value = false;
    }
  }

  async function composeComicPages() {
    busy.value = true;
    error.value = "";
    try {
      const result = await api(`/api/projects/${projectId.value}/comic/compose`, { method: "POST" });
      await load(true);
      await loadWorkspace("export");
      return result;
    } catch (err) {
      error.value = err instanceof Error ? err.message : "整页没有拼成";
      throw err;
    } finally {
      busy.value = false;
    }
  }

  async function renderModelShowcase() {
    busy.value = true;
    error.value = "";
    try {
      const result = await api(`/api/projects/${projectId.value}/model-showcase`, { method: "POST" });
      await load(true);
      await loadWorkspace("character");
      return result;
    } catch (err) {
      error.value = err instanceof Error ? err.message : "产品展示图没有渲染完成";
      throw err;
    } finally {
      busy.value = false;
    }
  }

  async function compressModel() {
    busy.value = true;
    error.value = "";
    try {
      await api(`/api/projects/${projectId.value}/model-compress`, { method: "POST" });
    } catch (err) {
      error.value = err instanceof Error ? err.message : "模型没有压缩完成";
      throw err;
    } finally {
      busy.value = false;
    }
    await load(true);
    await loadWorkspace("character");
  }

  async function autoReelcue() {
    busy.value = true;
    error.value = "";
    try {
      const result = await api(`/api/projects/${projectId.value}/reelcue/auto`, { method: "POST" });
      await load(true);
      await loadWorkspace("timeline");
      return result;
    } catch (err) {
      error.value = err instanceof Error ? err.message : "自动配乐音效没有完成";
      throw err;
    } finally {
      busy.value = false;
    }
  }

  async function uploadCharacterModel(file: File) {
    const body = new FormData();
    body.append("file", file);
    const res = await fetch(`/api/projects/${projectId.value}/character-model`, { method: "POST", body });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(String(data.detail || "三维模型没有保存"));
    project.value = data as Project;
    await load(true);
    await loadWorkspace("character");
  }

  async function uploadCharacterVrm(file: File) {
    const body = new FormData();
    body.append("file", file);
    const res = await fetch(`/api/projects/${projectId.value}/character-vrm`, { method: "POST", body });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(String(data.detail || "VRM 模型没有保存"));
    project.value = data as Project;
    await load(true);
    await loadWorkspace("character");
  }

  async function generateShotVideo(shotId: string, mode: "preview" | "final" = "preview") {
    busy.value = true;
    error.value = "";
    try {
      await api(`/api/projects/${projectId.value}/shots/${encodeURIComponent(shotId)}/video`, {
        method: "POST",
        body: JSON.stringify({ mode }),
      });
    } catch (err) {
      error.value = err instanceof Error ? err.message : "生视频没有成功";
      throw err;
    } finally {
      busy.value = false;
    }
    await load(true);
    await loadWorkspace("generate");
  }

  async function setFilmVersion(version: string) {
    await api(`/api/projects/${projectId.value}/film-version`, {
      method: "POST",
      body: JSON.stringify({ version }),
    });
    await load(true);
    await loadWorkspace("timeline");
  }

  async function createNextSeason() {
    return api<{ id: string; name: string }>(`/api/projects/${projectId.value}/next-season`, { method: "POST" });
  }

  async function applyArtStyle(styleId: string) {
    const data = await api<{ art_style: Record<string, unknown>; workspace: WorkspaceView }>(`/api/projects/${projectId.value}/art-style`, {
      method: "POST",
      body: JSON.stringify({ style_id: styleId }),
    });
    workspace.value = data.workspace;
    project.value = data.workspace.project;
    return data;
  }

  async function saveCodeAnim(engine: string, params: Record<string, unknown>, shotId = "") {
    return api(`/api/projects/${projectId.value}/code-animation/spec`, {
      method: "POST",
      body: JSON.stringify({ engine, params, shot_id: shotId }),
    });
  }

  async function runCodeAnim(engine: string, mode = "draft") {
    return api(`/api/projects/${projectId.value}/code-animation/run`, {
      method: "POST",
      body: JSON.stringify({ engine, mode }),
    });
  }

  async function attachCodeAnim(engine: string, enabled: boolean) {
    busy.value = true;
    error.value = "";
    try {
      const result = await api(`/api/projects/${projectId.value}/code-animation/attach`, {
        method: "POST",
        body: JSON.stringify({ engine, enabled }),
      });
      await load(true);
      await loadWorkspace("timeline");
      return result;
    } catch (err) {
      error.value = err instanceof Error ? err.message : "代码动画没有加入成片";
      throw err;
    } finally {
      busy.value = false;
    }
  }

  async function planUnitRoutes() {
    return api(`/api/projects/${projectId.value}/units/routes`, { method: "POST" });
  }

  async function saveAdBrand(body: Record<string, unknown>) {
    await api(`/api/projects/${projectId.value}/ad-brand`, { method: "POST", body: JSON.stringify(body) });
    await load(true);
  }

  async function exportAdVersions(durations: number[], aspects: string[], useBrand: boolean) {
    const data = await api<Record<string, unknown>>(`/api/projects/${projectId.value}/ad-versions`, {
      method: "POST",
      body: JSON.stringify({ durations, aspects, use_brand: useBrand }),
    });
    await load(true);
    await loadWorkspace("export");
    return data;
  }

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
  watch(projectId, () => {
    void load();
  });

  return {
    projectId,
    project,
    workspace,
    script,
    error,
    busy,
    watermark,
    watermarkId,
    filmWatermark,
    dirty,
    cueDirty,
    cueDraft,
    noteTime,
    noteText,
    clientText,
    coverTime,
    coverTitle,
    exportJianying,
    redrawText,
    shotTemplate,
    filmPlayer,
    selectedShot,
    payload,
    files,
    jianyingStatus,
    characterNeeded,
    characterReady,
    characterRenders,
    stepText,
    kind,
    subtype,
    isGraphic,
    isThree,
    scriptWord,
    scriptConfirmHint,
    userNeed,
    nextText,
    voiceReason,
    riskNotes,
    reviewNotes,
    pendingReviewNotes,
    clientNotes,
    visionReviews,
    visionShots,
    fallbackNote,
    directors,
    lights,
    aesthetics,
    dims,
    directorPreset,
    directorBorrow,
    borrowDim,
    lightPreset,
    aestheticPreset,
    styleLockText,
    shotStatus,
    useCurrentTime,
    load,
    loadWorkspace,
    saveScript,
    revert,
    confirmScript,
    makeLooks,
    confirmHead,
    confirmBody,
    makeStoryboard,
    makePreview,
    confirmPreview,
    generate,
    listenVoice,
    lockVoice,
    makeVoice,
    makeSubtitles,
    saveProofread,
    confirmProofread,
    assembleFilm,
    confirmFilm,
    exportSample,
    exportFilm,
    exportJianyingDraft,
    installJianyingDraft,
    addReviewNote,
    remakeNoted,
    recutFilm,
    recordClientNote,
    redrawShot,
    applyShotTemplate,
    restoreShot,
    saveDirectorLock,
    saveAsTemplate,
    pickCover,
    exportDeliver,
    sendNext,
    oneClick,
    saveCombo,
    writePrevis,
    threeD,
    uploadLook,
    applyDirectorToShot,
    rerunCanvas,
    updateTimeline,
    saveAssets,
    translateSubtitles,
    exportPlatforms,
    canvasAssist,
    canvasAssistApply,
    dubMultilang,
    relayoutMultilangText,
    saveAudioAsset,
    deleteAudioAsset,
    saveSfxCues,
    previewMultilangDub,
    lockMultilangDub,
    submitLine,
    cancelLine,
    refreshLines,
    switchUnit,
    nextUnit,
    prevUnit,
    updateUnitCount,
    saveIntake,
    loadChapter,
    exportTables,
    exportPrintPdf,
    removeSilence,
    normalizeLoudness,
    analyzeNovel,
    uploadShotLive,
    generateShotVideo,
    compressModel,
    renderModelShowcase,
    generateBgm,
    exportPromoSpecs,
    composeComicPages,
    generateShotCinetic,
    generateShotLemo,
    autoReelcue,
    uploadCharacterVrm,
    uploadCharacterModel,
    setFilmVersion,
    createNextSeason,
    applyArtStyle,
    saveCodeAnim,
    runCodeAnim,
    attachCodeAnim,
    planUnitRoutes,
    saveAdBrand,
    exportAdVersions,
  };
}

export type ProjectWorkspace = ReturnType<typeof createProjectWorkspace>;
