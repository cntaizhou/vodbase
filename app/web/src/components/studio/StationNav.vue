<template>
  <nav class="station-nav">
    <div v-for="group in groups" :key="group.id" class="nav-group">
      <div class="nav-group-title">{{ t(group.titleKey) }}</div>
      <button
        v-for="item in itemsOf(group.id)"
        :key="item.id"
        type="button"
        class="station-link"
        :class="{ active: item.id === current }"
        :title="item.name"
        @click="$emit('open', item.id)"
      >
        <em class="station-code">{{ item.code }}</em>
        <span>{{ stationLabel(item.id, item.name) }}</span>
      </button>
    </div>
  </nav>
</template>

<script setup lang="ts">
import { t } from "../../i18n";
import { STATION_GROUPS, TOOL_STATIONS, stationLabel, type StationGroup } from "../../workspace/stations";

defineProps<{ current: string }>();
defineEmits<{ open: [station: string] }>();

const groups = STATION_GROUPS;

function itemsOf(group: StationGroup) {
  return TOOL_STATIONS.filter((item) => item.group === group);
}
</script>
