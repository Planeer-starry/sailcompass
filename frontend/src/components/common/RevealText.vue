<template>
  <span class="reveal-text" :class="'reveal-text--' + variant">
    <span v-if="variant === 'typewriter'" class="readable-text">{{ text }}</span>
    <span aria-hidden="true">
      <span v-for="(character, index) in Array.from(text)" :key="index" class="reveal-character"
        :style="{ '--character-index': index }">{{ character }}</span>
    </span>
  </span>
</template>

<script setup lang="ts">
defineProps<{ text: string; variant: 'wordmark' | 'typewriter' }>()
</script>

<style scoped>
.readable-text {
  position: absolute;
  inline-size: 1px;
  block-size: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

.reveal-text--wordmark .reveal-character { display: inline-block; }

@media (prefers-reduced-motion: no-preference) {
  :global(.shell[data-home-intro="waiting"] .reveal-text .reveal-character) { opacity: 0; }

  :global(.shell[data-home-intro="playing"] .reveal-text--wordmark .reveal-character) {
    animation: character-reveal 350ms var(--ease-arrive) calc(var(--wordmark-start, 65ms) + var(--character-index) * 32ms) backwards;
    transform-origin: 50% 80%;
  }

  :global(.shell[data-home-intro="playing"] .reveal-text--typewriter .reveal-character) {
    animation: type-character 1ms step-end calc(300ms + var(--character-index) * 31ms) backwards;
  }
}

@keyframes character-reveal {
  from { opacity: 0; transform: translateY(6px) scaleY(.73) skewY(-8deg); filter: blur(2px); }
  to { opacity: 1; transform: none; filter: none; }
}

@keyframes type-character {
  from { opacity: 0; }
  to { opacity: 1; }
}
</style>
