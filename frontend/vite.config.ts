import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    // Playwright on Windows can hold an exclusive lock on active .crdownload files.
    watch: { ignored: ['**/test-results*/**'] },
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false },
      '/static/generated': 'http://127.0.0.1:8000',
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          markdown: ['marked', 'dompurify'],
        },
      },
    },
  },
})
