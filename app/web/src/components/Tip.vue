<template>
  <span ref="reference" class="tip-wrap" @mouseenter="open = true" @mouseleave="open = false" @focusin="open = true" @focusout="open = false">
    <slot />
    <span v-if="open" ref="floating" class="tip-box" :style="floatingStyles">{{ text }}</span>
  </span>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { autoUpdate, flip, offset, shift, useFloating } from "@floating-ui/vue";

defineProps<{ text: string }>();

const open = ref(false);
const reference = ref<HTMLElement | null>(null);
const floating = ref<HTMLElement | null>(null);
const { floatingStyles } = useFloating(reference, floating, {
  placement: "top",
  whileElementsMounted: autoUpdate,
  middleware: [offset(6), flip(), shift()],
});
</script>
