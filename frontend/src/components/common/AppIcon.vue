<template>
  <svg
    class="app-icon"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.65"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    focusable="false"
  >
    <path :d="paths[name]" />
  </svg>
</template>

<script setup lang="ts">
const paths = {
  compass: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm3.7 5.3-2.1 5.3-5.3 2.1 2.1-5.3 5.3-2.1Z',
  sail: 'M12 2.5v14M10 5 3.5 16h6.5M14 7l6 9h-6M2.5 19h19l-3.2 3H6l-3.5-3Z',
  box: 'm12 2.5 8.5 4.7v9.6L12 21.5l-8.5-4.7V7.2L12 2.5Zm-8.5 4.7 8.5 4.7 8.5-4.7M12 12v9.5m-4.2-17 8.5 4.7',
  warehouse: 'M3 21V8l9-5 9 5v13H3Zm4 0V11h10v10M7 16h10',
  bars: 'M3 20h18M5 16v-5h3v5H5Zm5.5 0V7h3v9h-3Zm5.5 0V3h3v13h-3Z',
  forecast: 'M4 4v16h16M7 15l4-4 3 2 6-7m-5 0h5v5',
  star: 'm12 2.8 2.8 5.7 6.3.9-4.5 4.5 1 6.3-5.6-3-5.6 3 1.1-6.3L3 9.4l6.2-.9L12 2.8Z',
  home: 'm3 10 9-7 9 7M5.5 9v11h13V9M9.5 20v-6h5v6',
  report: 'M7 3h7l5 5v13H5V3h2Zm7 0v5h5M8.5 12h7m-7 4h7',
  draft: 'M4 7V4h16v3M3 8h18v12H3ZM8 12h8m-8 4h5',
  compare: 'M12 3v18M4 7h5m-5 5h5m-5 5h5M15 7h5m-5 5h5m-5 5h5',
  cost: 'M4 4v16h16M8 15v2m4-6v6m4-9v9m4-13v13',
  plus: 'M12 5v14M5 12h14',
  link: 'M10 13a4 4 0 0 0 5.65 0l3-3a4 4 0 1 0-5.65-5.65l-1.7 1.7M14 11a4 4 0 0 0-5.65 0l-3 3a4 4 0 1 0 5.65 5.65l1.7-1.7',
  chat: 'M5 5h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8l-5 4v-4H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm2 4h10m-10 4h7',
  translate: 'M3 6h12M9 3v3m3.5 0C12 11 8.3 14.7 4 17m2-8c1.1 2.7 3.1 4.8 5.5 6M13 21l4-9 4 9m-7-2.5h6',
  image: 'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm2.5 3.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3ZM3 17l5-4 4 3 4-5 5 4',
  megaphone: 'M3 10v4a2 2 0 0 0 2 2h3l10 4V4L8 8H5a2 2 0 0 0-2 2Zm5-2v8m-2 0 2 5h3l-2-5m12-6v4',
  tools: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  book: 'M12 6v15M3 4h4a7 7 0 0 1 5 2 7 7 0 0 1 5-2h4v14h-4a7 7 0 0 0-5 2 7 7 0 0 0-5-2H3V4Z',
  info: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 8v5m0-8h.01',
  settings: 'm10 3-.6 2.8-2 .9-2.6-1-2 3.4 2.2 1.8v2.2l-2.2 1.8 2 3.4 2.6-1 2 .9.6 2.8h4l.6-2.8 2-.9 2.6 1 2-3.4-2.2-1.8v-2.2l2.2-1.8-2-3.4-2.6 1-2-.9L14 3h-4Zm2 6a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z',
  edit: 'm16 4 4 4M4 20l4.6-.9L21 6.7a1 1 0 0 0 0-1.4l-2.3-2.3a1 1 0 0 0-1.4 0L5 15.4 4 20Zm9 0h8',
  spark: 'M10 3c0 5-2 7-7 7 5 0 7 2 7 7 0-5 2-7 7-7-5 0-7-2-7-7Zm8 11v6m-3-3h6m-2-14v4m-2-2h4',
  camera: 'M4 7h4l1.5-2h5L16 7h4a1 1 0 0 1 1 1v11H3V8a1 1 0 0 1 1-1Zm8 3a3 3 0 1 0 0 6 3 3 0 0 0 0-6Z',
  calendar: 'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM7.5 3v4m9-4v4M3 10h18M8 15h.01M12 15h.01M16 15h.01',
  insight: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM3 12h18M12 3c2.1 2.1 3.5 5.4 3.5 9s-1.4 6.9-3.5 9c-2.1-2.1-3.5-5.4-3.5-9S9.9 5.1 12 3Z',
  shield: 'M12 3 4.5 6v5.5c0 4 2.7 7 7.5 9.5 4.8-2.5 7.5-5.5 7.5-9.5V6L12 3Zm-3 9 2 2 4-4',
  certificate: 'M11 19H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v4M7 8h10M7 12h4m5 6a3.5 3.5 0 1 1 0-7 3.5 3.5 0 0 1 0 7Zm-2 0-1 4 3-1.5 3 1.5-1-4',
  user: 'M12 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Zm-7 9v-1.5a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5V20',
  search: 'M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13Zm5-1.5L21 21',
  bell: 'M18 9a6 6 0 0 0-12 0c0 6-2 6.5-2 8h16c0-1.5-2-2-2-8Zm-8 11a2 2 0 0 0 4 0',
  quality: 'M9 5H5v16h14V5h-4M9 3h6v4H9V3Zm0 11 2 2 4-4',
  arrow: 'M4 12h15m-6-6 6 6-6 6',
  refresh: 'M20 4v5h-5m4.5 0a8 8 0 1 0 .5 6',
  chevron: 'm9 6 6 6-6 6',
  more: 'M5 12h.01M12 12h.01M19 12h.01',
  check: 'm5.5 12 4 4 9-9',
  menu: 'M4 6h16M4 12h16M4 18h16',
  close: 'm6 6 12 12M18 6 6 18',
  trash: 'M4 6h16M9 6V3h6v3m3 0-1 14a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1L6 6m4 4v7m4-7v7',
  alert: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 4v6m0 4h.01',
  download: 'M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4',
  upload: 'M12 16V4m-4 4 4-4 4 4M4 16v4h16v-4',
} as const

defineProps<{ name: keyof typeof paths }>()
</script>

<style scoped>
.app-icon {
  display: inline-block;
  flex: none;
  width: 1.25em;
  height: 1.25em;
  vertical-align: middle;
}
</style>
