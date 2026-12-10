<template>
  <span class="decode-title">
    <span class="visually-hidden">{{ lines.join('') }}</span>
    <span class="decode-visual" aria-hidden="true">
      <span v-for="(line, index) in displayLines" :key="index" class="decode-line">
        <span v-for="(character, cell) in line" :key="cell"
          :data-decoded="character === lines[index][cell]">{{ character }}</span>
      </span>
    </span>
  </span>
</template>

<script setup lang="ts">
import { onBeforeUnmount, shallowRef, watch } from 'vue'

const props = defineProps<{ lines: string[]; active: boolean }>()
const displayLines = shallowRef(props.lines)
const glyphs = '山川舟潮星弦雨日航青海山北溯光'
let frame = 0

watch(() => props.active, (active) => {
  cancelAnimationFrame(frame)
  displayLines.value = props.lines
  if (!active) return
  const start = performance.now()
  let lastStep = -1
  const total = props.lines.join('').length

  function decode(now: number) {
    const elapsed = now - start
    const settled = Math.max(0, Math.floor((elapsed - 130) / 51))
    if (settled >= total) {
      displayLines.value = props.lines
      return
    }
    const step = Math.floor(elapsed / 50)
    if (lastStep !== step) {
      lastStep = step
      let cell = 0
      displayLines.value = props.lines.map(line => Array.from(line, character => {
        const index = cell++
        const glyph = glyphs[(index * 7 + step * 3) % glyphs.length]
        return index < settled ? character : glyph === character ? '※' : glyph
      }).join(''))
    }
    frame = requestAnimationFrame(decode)
  }
  decode(start)
}, { immediate: true })

onBeforeUnmount(() => cancelAnimationFrame(frame))
</script>

<style scoped>
.decode-line { display: block; }
.decode-line:last-child { color: var(--c-primary); }
.decode-line > span { display: inline-block; inline-size: 1em; letter-spacing: 0; }
.decode-line > span[data-decoded="false"] { color: var(--c-primary); opacity: .76; }
</style>
