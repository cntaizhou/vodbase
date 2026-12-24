<template>
  <section class="station-shell">
    <header class="station-head">
      <div>
        <h1>{{ title }}</h1>
        <p class="muted">{{ hint }}</p>
      </div>
      <div class="row">
        <button class="secondary" type="button" @click="$emit('back')">回到主工作台</button>
        <button type="button" :disabled="!nextId" @click="$emit('next')">送入下一步</button>
      </div>
    </header>
    <div class="station-body">
      <div class="station-main">
        <slot />
      </div>
      <aside class="station-out">
        <h3>本台产出</h3>
        <p class="muted">修改前会保留上一版。下游分工作台读取同一份交接文件。</p>
        <div v-for="item in files" :key="item.name" class="muted">
          {{ item.name }} · {{ item.exists ? "已有" : "未写" }} · {{ item.writer }}
        </div>
        <slot name="confirm" />
      </aside>
    </div>
  </section>
</template>

<script setup lang="ts">
defineProps<{
  title: string;
  hint: string;
  nextId: string;
  files: { name: string; writer: string; exists: boolean }[];
}>();
defineEmits<{ back: []; next: [] }>();
</script>
