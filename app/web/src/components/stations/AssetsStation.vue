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
      <h2>视觉设定</h2>
      <pre class="plain">{{ ws.payload.value.visual_bible || "还没有写出视觉设定。" }}</pre>
    </section>
    <section class="card">
      <h2>风格模板库</h2>
      <p class="muted">风格模板仍用原来的模板库。套用后确认点不变。</p>
      <TemplatesView />
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { useRoute } from "vue-router";
import TemplatesView from "../../views/TemplatesView.vue";
import { useWorkspace } from "../../workspace/context";

const ws = useWorkspace();
const route = useRoute();
const assets = computed(() => ws.workspace.value?.assets || []);

function stationPath(station: string) {
  return `/project/${route.params.id}/s/${station}`;
}
</script>
