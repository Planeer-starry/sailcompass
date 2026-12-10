<template>
  <section class="ask-card bento-card" aria-labelledby="overview-ask-title" data-home-reveal="scroll">
    <h2 id="overview-ask-title"><span class="section-emblem"><AppIcon name="compass" /></span> 小罗盘</h2>
    <RouterLink class="suggestion action-card" :to="questionRoute('第一份出海报告需要从哪一步开始？')">
      <AppIcon name="chat" /> <span>需要从哪一步开始？</span> <AppIcon name="arrow" />
    </RouterLink>
    <RouterLink to="/ask" class="action-button open-ask">打开问答 <AppIcon name="arrow" /></RouterLink>
    <details>
      <summary>更多问题</summary>
      <div class="questions">
        <RouterLink v-for="question in questions" :key="question" class="suggestion action-card" :to="questionRoute(question)">
          <AppIcon name="chat" /> <span>{{ question }}</span> <AppIcon name="arrow" />
        </RouterLink>
        <form class="ask-form" @submit.prevent="submit">
          <input v-model.trim="questionInput" aria-label="你的出海问题" :maxlength="ASK_QUESTION_LIMIT" placeholder="输入你的问题…" />
          <button type="submit" class="action-button action-button--primary" aria-label="前往小罗盘问答" :disabled="!questionInput">
            <AppIcon name="arrow" />
          </button>
        </form>
      </div>
    </details>
  </section>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppIcon from '@/components/common/AppIcon.vue'
import { ASK_QUESTION_LIMIT } from '@/composables/useAskConversation'

const router = useRouter()
const questionInput = ref('')
const questions = ['当前类目的竞争情况如何？', '哪些商品关键词更有潜力？', '如何优化产品定价？']

function questionRoute(question: string) {
  return { name: 'Ask', query: { q: question } }
}

function submit() {
  if (questionInput.value) void router.push(questionRoute(questionInput.value.slice(0, ASK_QUESTION_LIMIT)))
}
</script>

<style scoped>
.ask-card { display: grid; align-content: start; gap: var(--sp-3); padding: var(--bento-padding); --bento-surface: var(--surface-feature-card); --home-reveal-delay: 110ms; }
h2 { display: flex; align-items: center; gap: var(--sp-2); margin: 0; font-size: var(--fs-section); line-height: var(--lh-section); }
.suggestion { display: grid; grid-template-columns: auto minmax(0,1fr) auto; align-items: center; gap: var(--sp-2); min-height: var(--h-control); padding: var(--sp-2) var(--sp-3); border: 1px solid var(--c-line); border-radius: var(--r-control); background: var(--c-card); color: var(--c-ink); text-decoration: none; }
.suggestion .app-icon, summary { color: var(--c-primary); }
.suggestion:hover { background: var(--c-selected); border-color: var(--c-selected-line); }
.open-ask { justify-self: start; }
summary { width: fit-content; min-height: 32px; cursor: pointer; }
.questions { display: grid; gap: var(--sp-2); padding-top: var(--sp-1); }
.ask-form { display: flex; gap: var(--sp-2); min-width: 0; }
.ask-form input { flex: 1 1 0; min-width: 0; min-height: var(--h-control); padding: 0 var(--sp-3); border: 1px solid var(--c-input-line); border-radius: var(--r-control); background: var(--c-frost); color: var(--c-ink); font: inherit; }
.ask-form button { flex: none; width: var(--h-control); padding-inline: 0; }
:is(a, input, summary):focus-visible { outline: none; box-shadow: var(--focus-ring); }
</style>
