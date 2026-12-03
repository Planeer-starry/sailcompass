<template>
  <section class="markdown-view" :class="{ 'markdown-view--compact': compact }">
    <nav v-if="toc.length" class="md-toc" aria-label="内容目录">
      <p class="md-toc-title">目录</p>
      <ul class="md-toc-list">
        <li v-for="item in toc" :key="item.id" class="md-toc-item" :class="`md-toc-item--h${item.level}`">
          <a class="md-toc-link" :href="`#${item.id}`" @click.prevent="scrollTo(item.id)">
            {{ item.text }}
          </a>
        </li>
      </ul>
    </nav>
    <!-- html 已由 DOMPurify 清洗，锚点 id 由下方脚本注入，故此处可直接渲染。 -->
    <article ref="bodyRef" class="md-body" v-html="html"></article>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

interface TocItem {
  id: string
  text: string
  level: 2 | 3
}

type RenderedMarkdown = { html: string; toc: TocItem[] }

const props = defineProps<{ content: string; compact?: boolean; cacheSize?: number }>()
const bodyRef = ref<HTMLElement | null>(null)
const recentDocuments = new Map<string, RenderedMarkdown>()

function slugify(text: string, index: number): string {
  const base = text
    .trim()
    .toLowerCase()
    .replace(/[^\w\u4e00-\u9fa5-]+/g, '-')
    .replace(/^-+|-+$/g, '')
  return base ? `md-${base}` : `md-heading-${index + 1}`
}

function renderDocument(raw: string): RenderedMarkdown {
  const clean = DOMPurify.sanitize(raw, { RETURN_DOM: true })
  const headings = clean.querySelectorAll('h2, h3')
  const toc: TocItem[] = []
  const used = new Set<string>()

  headings.forEach((heading, index) => {
    const text = (heading.textContent ?? '').trim()
    const base = slugify(text, index)
    let id = base
    let seq = 2
    while (used.has(id)) {
      id = `${base}-${seq}`
      seq += 1
    }
    used.add(id)
    heading.setAttribute('id', id)
    toc.push({ id, text, level: heading.tagName.toLowerCase() === 'h2' ? 2 : 3 })
  })

  return { html: clean.innerHTML, toc }
}

const rendered = computed(() => {
  const content = props.content ?? ''
  const limit = props.cacheSize ?? 0
  if (props.compact) return { html: DOMPurify.sanitize(marked.parse(content, { async: false })), toc: [] }
  const cached = recentDocuments.get(content)
  if (cached) return cached
  const document = renderDocument(marked.parse(content, { async: false }))
  if (limit > 0) {
    recentDocuments.set(content, document)
    if (recentDocuments.size > limit) {
      const oldest = recentDocuments.keys().next()
      if (!oldest.done) recentDocuments.delete(oldest.value)
    }
  }
  return document
})

const html = computed(() => rendered.value.html)
const toc = computed(() => rendered.value.toc)

function scrollTo(id: string): void {
  const target = bodyRef.value?.querySelector<HTMLElement>(`[id="${id}"]`)
  target?.scrollIntoView?.({ block: 'start' })
}
</script>

<style scoped>
.markdown-view {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
}

.md-toc {
  padding: var(--sp-3) var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
}

.md-toc-title {
  margin: 0 0 var(--sp-2);
  color: var(--c-ink-2);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
}

.md-toc-list {
  margin: 0;
  padding: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: var(--sp-1);
}

.md-toc-item--h3 {
  padding-left: var(--sp-4);
}

.md-toc-link {
  display: inline-block;
  color: var(--c-primary);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
  text-decoration: none;
  border-radius: var(--r-control);
}

.md-toc-link:hover {
  text-decoration: underline;
}

.md-toc-link:focus-visible {
  outline: none;
  box-shadow: var(--focus-ring);
}

.md-body {
  padding: var(--sp-4);
  background: var(--c-card);
  border: 1px solid var(--c-line);
  border-radius: var(--r-card);
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  overflow-wrap: anywhere;
}

.markdown-view--compact .md-body {
  padding: var(--sp-3);
  border-radius: 14px 14px 14px 3px;
  overflow-x: auto;
}

.markdown-view--compact .md-body :deep(:last-child) { margin-bottom: 0; }
.markdown-view--compact .md-body :deep(img) { max-width: 100%; height: auto; }

.md-body :deep(h2) {
  margin: var(--sp-6) 0 var(--sp-3);
  color: var(--c-ink);
  font-size: var(--fs-section);
  line-height: var(--lh-section);
  scroll-margin-top: var(--sp-8);
}

.md-body :deep(h2:first-child) {
  margin-top: 0;
}

.md-body :deep(h3) {
  margin: var(--sp-4) 0 var(--sp-2);
  color: var(--c-ink);
  font-size: var(--fs-body);
  line-height: var(--lh-body);
  font-weight: 700;
  scroll-margin-top: var(--sp-8);
}

.md-body :deep(p) {
  margin: 0 0 var(--sp-3);
}

.md-body :deep(ul),
.md-body :deep(ol) {
  margin: 0 0 var(--sp-3);
  padding-left: var(--sp-6);
}

.md-body :deep(li) {
  margin: 0 0 var(--sp-1);
}

.md-body :deep(a) {
  color: var(--c-primary);
}

.md-body :deep(table) {
  width: 100%;
  border-collapse: collapse;
  margin: 0 0 var(--sp-3);
  font-size: var(--fs-body);
}

.md-body :deep(th),
.md-body :deep(td) {
  padding: var(--sp-2);
  border: 1px solid var(--c-line);
  text-align: left;
  vertical-align: top;
}

.md-body :deep(blockquote) {
  margin: 0 0 var(--sp-3);
  padding: var(--sp-2) var(--sp-3);
  border-left: 3px solid var(--c-primary);
  background: var(--c-selected);
  color: var(--c-ink-2);
}

.md-body :deep(code) {
  padding: 0 var(--sp-1);
  border-radius: var(--r-control);
  background: var(--c-bg);
  color: var(--c-ink);
}

.md-body :deep(pre) {
  margin: 0 0 var(--sp-3);
  padding: var(--sp-3);
  overflow-x: auto;
  border-radius: var(--r-control);
  background: var(--c-bg);
}
</style>
