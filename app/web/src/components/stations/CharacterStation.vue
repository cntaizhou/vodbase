<template>
  <section class="card">
    <h2>角色定妆</h2>
    <p class="muted">先锁定角色外形。能做三维时，先看头部渲染图，再看全身渲染图。这些图只作后面生图和生视频的参考，不单独成为一条画面路线。</p>
    <p v-if="!ws.payload.value.script_confirmed" class="muted">确认剧本后才能做角色定妆。</p>
    <p v-if="ws.payload.value.character?.fallback_note" class="muted">{{ ws.payload.value.character.fallback_note }}</p>
    <button v-if="ws.payload.value.script_confirmed && !ws.payload.value.character?.look_file && ws.payload.value.kind !== 'three'" @click="ws.makeLooks" :disabled="ws.busy.value">做出角色定妆</button>
    <button v-if="ws.payload.value.script_confirmed && ws.payload.value.kind === 'three'" @click="ws.threeD" :disabled="ws.busy.value">
      {{ subtype === "3D 角色" ? "开始 3D 生成" : "生成 3D 场景/产品展示视图" }}
    </button>
    <p v-if="ws.payload.value.kind === 'three' && subtype === '3D 角色'" class="muted">立体内容走 3D 角色：确认剧本后，先上传或生成定妆图，再做 3D 生成，先看头部渲染图，再看全身渲染图。</p>
    <p v-else-if="ws.payload.value.kind === 'three'" class="muted">立体内容 · {{ subtype }}：确认剧本后，用 Blender 生成三个展示视角；没有 Blender 时生成平面示意并说明回退。多个账号或作品同时用显卡时，后提交的会显示显卡排队。</p>
    <div v-if="ws.payload.value.script_confirmed && ws.payload.value.kind === 'three' && subtype !== '3D 角色'" class="row" style="margin-top: 8px">
      <button class="secondary" type="button" :disabled="lineBusy" @click="submitShowcaseLine">后台生成展示视图（排队）</button>
      <span v-if="lineNote" class="muted">{{ lineNote }}</span>
    </div>
    <div v-if="showcaseFrames.length" style="margin-top: 10px">
      <div class="muted">3D 展示视图（{{ ws.workspace.value?.three_showcase?.engine || "Blender" }}）</div>
      <div class="row" style="margin-top: 6px">
        <img v-for="url in showcaseFrames" :key="url" :src="url" alt="3D 展示视图" style="max-width: 200px; border-radius: 8px; background: #f4f1ea" />
      </div>
      <p v-if="ws.workspace.value?.three_showcase?.note" class="muted">{{ ws.workspace.value?.three_showcase?.note }}</p>
    </div>
    <div v-if="ws.payload.value.script_confirmed" style="margin-top: 10px">
      <label>也可以手动上传定妆图</label>
      <input type="file" accept="image/png,image/jpeg,image/webp" :disabled="lookBusy" @change="onLookFile" />
      <p v-if="lookNote" class="muted">{{ lookNote }}</p>
    </div>
    <div v-if="ws.files.value.character_look" style="margin-top: 10px">
      <div class="muted">定妆图</div>
      <img :src="ws.files.value.character_look" alt="角色定妆" style="max-width: 240px; background: #f4f1ea" />
    </div>
    <div v-if="ws.files.value.character_head && !ws.payload.value.character?.head_confirmed" style="margin-top: 10px">
      <div class="muted">请先确认头部渲染图</div>
      <img :src="ws.files.value.character_head" alt="头部渲染" style="max-width: 240px; background: #f4f1ea" />
      <div class="row" style="margin-top: 8px">
        <button @click="ws.confirmHead" :disabled="ws.busy.value">确认头部</button>
      </div>
    </div>
    <div v-if="ws.payload.value.character?.head_confirmed && ws.files.value.character_body && !ws.payload.value.character?.body_confirmed" style="margin-top: 10px">
      <div class="muted">请再确认全身渲染图</div>
      <img :src="ws.files.value.character_body" alt="全身渲染" style="max-width: 240px; background: #f4f1ea" />
      <div class="row" style="margin-top: 8px">
        <button @click="ws.confirmBody" :disabled="ws.busy.value">确认全身</button>
      </div>
    </div>
    <div v-if="ws.characterRenders.value.length" class="row" style="margin-top: 10px; flex-wrap: wrap">
      <div v-for="item in ws.characterRenders.value" :key="item.url" style="margin: 6px">
        <div class="muted">{{ item.name }}</div>
        <img :src="item.url" :alt="item.name" style="max-width: 140px; background: #f4f1ea" />
      </div>
    </div>
    <p v-if="ws.payload.value.script_confirmed && !ws.characterNeeded.value" class="muted">这部作品当前不需要固定角色，可以单独打开本台查看。</p>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from "vue";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const lookBusy = ref(false);
const lookNote = ref("");
const lineBusy = ref(false);
const lineNote = ref("");

async function submitShowcaseLine() {
  lineBusy.value = true;
  lineNote.value = "";
  try {
    await ws.submitLine("three-showcase");
    lineNote.value = "已提交后台线路，显卡被占用时会排队。进度在主工作台「并行线路」里看。";
  } catch (err) {
    lineNote.value = err instanceof Error ? err.message : "后台展示视图没有提交";
  } finally {
    lineBusy.value = false;
  }
}
const subtype = computed(() => String(ws.payload.value.subtype || "3D 角色"));
const showcaseFrames = computed(() => {
  const frames = (ws.workspace.value?.three_showcase?.frames || []) as string[];
  const project = ws.project.value as (Record<string, any> | null);
  const account = String(project?.account || "local");
  const pid = String(project?.id || ws.projectId.value);
  const stamp = String(project?.updated_at || "").replace(/[ :]/g, "");
  return frames.map((rel) => `/media/projects/${account}/${pid}/${rel}?t=${stamp}`);
});

async function onLookFile(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  lookBusy.value = true;
  lookNote.value = "";
  try {
    const dataUrl = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => reject(new Error("定妆图读不出来"));
      reader.readAsDataURL(file);
    });
    await ws.uploadLook(dataUrl);
    lookNote.value = "定妆图已上传。三维头部和全身确认规则不变。";
  } catch (err) {
    lookNote.value = err instanceof Error ? err.message : "定妆图没有上传";
  } finally {
    lookBusy.value = false;
    input.value = "";
  }
}
</script>
