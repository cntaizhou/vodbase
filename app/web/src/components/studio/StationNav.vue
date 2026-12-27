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
        <span>{{ item.name }}</span>
      </button>
    </div>
  </nav>
</template>

<script setup lang="ts">
import { computed } from "vue";
import { t } from "../../i18n";
import { STATION_GROUPS, STATIONS, type StationGroup } from "../../workspace/stations";

type NavStation = { id: string; code: string; name: string; next?: string; group?: string };
const props = defineProps<{ current: string; stations?: NavStation[] }>();
defineEmits<{ open: [station: string] }>();

const visible = computed<NavStation[]>(() => {
  const list = props.stations && props.stations.length ? props.stations : (STATIONS as NavStation[]);
  return list.filter((item) => item.id !== "home");
});
const groups = computed(() => STATION_GROUPS.filter((group) => visible.value.some((item) => stationGroup(item) === group.id)));

function stationGroup(item: NavStation): StationGroup {
  if (item.group && STATION_GROUPS.some((group) => group.id === item.group)) return item.group as StationGroup;
  return (STATIONS.find((row) => row.id === item.id)?.group || "prewrite") as StationGroup;
}

function itemsOf(group: string) {
  return visible.value.filter((item) => stationGroup(item) === group);
}
</script>
