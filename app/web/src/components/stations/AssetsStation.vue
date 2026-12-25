<template>
  <div>
    <section class="card">
      <h2>本作品资产</h2>
      <p class="muted">角色、场景、道具、音色都从同一部作品读取，并链到定妆。</p>
      <p v-if="!assets.length" class="muted">还没有列出资产。确认剧本并做出定妆后会出现在这里。</p>
      <div class="grid six">
        <div v-for="item in assets" :key="item.id" class="card text-card">
          <img v-if="item.url && !item.url.endsWith('.wav')" :src="item.url" :alt="item.name" />
          <strong>{{ item.name }}</strong>
          <div class="muted">{{ item.kind }}</div>
          <router-link v-if="item.station === 'character'" :to="stationPath('character')">去定妆</router-link>
        </div>
      </div>
    </section>
    <section class="card">
      <h2>提示词资产</h2>
      <p class="muted">每个角色、场景、道具保留固定描述词和连戏锁要点。后面的首帧、生图和看图校对会逐字复用这里的描述词。换装、受伤等状态变化请另建一项。</p>
      <div v-for="(item, index) in editable" :key="item.id || index" class="cue-row">
        <strong>{{ item.name || item.id }}</strong>
        <span class="muted"> · {{ item.kind }}</span>
        <label>名称</label>
        <input v-model="item.name" />
        <label>描述词（逐字复用）</label>
        <textarea v-model="item.desc" rows="2"></textarea>
        <label>提示词补充</label>
        <textarea v-model="item.prompt" rows="2" placeholder="可选：生图时的外观和材质补充"></textarea>
        <label>连戏锁要点</label>
        <textarea v-model="item.continuity" rows="2" placeholder="可选：跨镜头不能变的要点"></textarea>
      </div>
      <div class="row" style="margin-top: 10px">
        <button class="secondary" type="button" @click="addAsset">新增一项资产</button>
        <button type="button" :disabled="saving || !editable.length" @click="save">保存提示词资产</button>
      </div>
      <p v-if="note" class="muted">{{ note }}</p>
    </section>
    <section class="card">
      <h2>视觉设定</h2>
      <pre class="plain">{{ ws.payload.value.visual_bible || "还没有写出视觉设定。" }}</pre>
    </section>
    <ArtStyleLibrary />
    <section class="card">
      <h2>风格模板库</h2>
      <p class="muted">风格模板仍用原来的模板库。套用后确认点不变。</p>
      <TemplatesView />
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { useRoute } from "vue-router";
import TemplatesView from "../../views/TemplatesView.vue";
import { useWorkspace } from "../../workspace/context";
import ArtStyleLibrary from "./ArtStyleLibrary.vue";

type AssetDraft = { id: string; name: string; kind: string; desc: string; prompt: string; continuity: string };

const ws = useWorkspace();
const route = useRoute();
const assets = computed(() => ws.workspace.value?.assets || []);
const editable = ref<AssetDraft[]>([]);
const saving = ref(false);
const note = ref("");

function seedFromPayload() {
  const payload = ws.payload.value as Record<string, any>;
  const prompts = (payload.asset_prompts || {}) as Record<string, any>;
  const locked = (payload.locked_assets || []) as Record<string, any>[];
  const list: AssetDraft[] = [];
  const seen = new Set<string>();
  for (const item of locked) {
    const id = String(item.id || item.name || `asset-${list.length}`);
    if (seen.has(id)) continue;
    seen.add(id);
    const saved = prompts[id] || {};
    list.push({
      id,
      name: String(saved.name || item.name || id),
      kind: String(item.kind || "资产"),
      desc: String(saved.desc || item.desc || ""),
      prompt: String(saved.prompt || item.prompt || ""),
      continuity: String(saved.continuity || item.continuity || ""),
    });
  }
  for (const item of assets.value) {
    if (item.kind !== "角色" && item.kind !== "场景" && item.kind !== "道具") continue;
    const id = item.kind === "角色" && item.id === "character-look" ? "character-look" : item.id;
    if (seen.has(id)) continue;
    seen.add(id);
    const saved = prompts[id] || {};
    list.push({
      id,
      name: String(saved.name || item.name || id),
      kind: String(item.kind || "资产"),
      desc: String(saved.desc || ""),
      prompt: String(saved.prompt || ""),
      continuity: String(saved.continuity || ""),
    });
  }
  editable.value = list;
}

function addAsset() {
  editable.value = [
    ...editable.value,
    { id: `asset-${Date.now()}`, name: "新角色", kind: "角色", desc: "", prompt: "", continuity: "" },
  ];
}

async function save() {
  saving.value = true;
  note.value = "";
  try {
    await ws.saveAssets(editable.value);
    note.value = "提示词资产已保存，改动前的视觉设定已保留上一版。";
  } catch (err) {
    note.value = err instanceof Error ? err.message : "提示词资产没有保存";
  } finally {
    saving.value = false;
  }
}

watch(
  () => [ws.payload.value.locked_assets, ws.payload.value.asset_prompts, assets.value],
  () => seedFromPayload(),
  { immediate: true, deep: true },
);

function stationPath(station: string) {
  return `/project/${route.params.id}/studio/${station}`;
}
</script>
