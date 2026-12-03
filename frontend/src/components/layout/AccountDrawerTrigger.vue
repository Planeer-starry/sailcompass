<template>
  <a href="#/account" :aria-haspopup="opensDialog ? 'dialog' : undefined"
    :aria-expanded="opensDialog ? expanded : undefined" :aria-controls="expanded ? 'account-drawer' : undefined" @click="activate">
    <slot />
  </a>
</template>

<script setup lang="ts">
import { computed, inject } from 'vue'
import { accountDrawerKey } from '@/composables/accountDrawer'

const drawer = inject(accountDrawerKey, null)
const opensDialog = drawer !== null
const expanded = computed(() => drawer?.value ?? false)

function activate(event: MouseEvent): void {
  if (!drawer || event.defaultPrevented || event.button !== 0
    || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  if (event.currentTarget instanceof HTMLElement) event.currentTarget.focus({ preventScroll: true })
  drawer.value = true
}
</script>
