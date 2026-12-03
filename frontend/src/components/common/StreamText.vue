<template>
  <pre class="stream-text"><template v-for="(line, index) in lines" :key="line.key"><span
    v-if="line.delay !== undefined" class="stream-line" :style="{ '--line-delay': line.delay + 'ms' }">{{ line.text }}</span><template
    v-else>{{ line.text }}</template>{{ index < lines.length - 1 ? '\n' : '' }}</template></pre>
</template>

<script setup lang="ts">
import { shallowRef, watch } from 'vue'

const props = defineProps<{ content: string }>()
const lines = shallowRef<{ key: string; text: string; delay?: number }[]>([])
let generation = 0
let nextRevealAt = 0

watch(() => props.content, (content, previousContent) => {
  const previous = content.startsWith(previousContent ?? '') ? lines.value : []
  const now = performance.now()
  if (!previous.length) {
    generation += 1
    nextRevealAt = now
  }

  lines.value = content.split(/\r\n|[\r\n]/).map((text, index) => {
    let delay = previous[index]?.delay
    if (delay === undefined && text.trim()) {
      delay = Math.round(Math.min(Math.max(0, nextRevealAt - now), 180))
      nextRevealAt = now + delay + 45
    }
    return { key: `${generation}-${index}`, text, delay }
  })
}, { immediate: true })
</script>

<style scoped>
.stream-text {
  margin: 0;
  font: inherit;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

@media (prefers-reduced-motion: no-preference) {
  .stream-line {
    animation: stream-line-arrive 240ms var(--ease-arrive) var(--line-delay) backwards;
  }
}

@keyframes stream-line-arrive {
  from { opacity: 0; }
  to { opacity: 1; }
}
</style>
