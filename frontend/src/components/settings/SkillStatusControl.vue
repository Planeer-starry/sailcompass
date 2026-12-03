<template>
  <div class="skill-status">
    <span class="status-label" :data-enabled="skill.enabled">{{ skill.enabled ? '已启用' : '已停用' }}</span>
    <button v-if="canManage" type="button" class="action-button" :disabled="pending"
      :aria-label="`${action} ${name}`" @click="toggle">
      {{ pending ? '正在保存…' : action }}
    </button>
    <p v-if="error" role="alert">{{ error }}</p>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { ApiError } from '@/api/client'
import { setSkillEnabled, type SkillLifecycle } from '@/api/endpoints/skills'

const props = defineProps<{
  name: string
  scope: 'project' | 'personal'
  skill: SkillLifecycle
  canManage?: boolean
}>()
const emit = defineEmits<{ updated: [lifecycle: SkillLifecycle] }>()
const pending = ref(false)
const error = ref('')
const action = computed(() => props.skill.enabled ? '停用' : '启用')
const controller = new AbortController()

async function toggle(): Promise<void> {
  if (pending.value || !props.canManage) return
  const current = props.skill
  const enabled = !current.enabled
  pending.value = true
  error.value = ''
  try {
    const { lifecycle } = await setSkillEnabled(props.scope, current, enabled, controller.signal)
    if (controller.signal.aborted) return
    if (lifecycle?.id !== current.id || lifecycle.enabled !== enabled || !Number.isSafeInteger(lifecycle.revision)
      || lifecycle.revision <= current.revision) throw new Error('Invalid Skill lifecycle')
    emit('updated', lifecycle)
  } catch (cause) {
    if (controller.signal.aborted) return
    const status = cause instanceof ApiError ? cause.status : 0
    error.value = status === 404 || status === 501 ? 'Skill 状态管理服务尚未接入。'
      : status === 409 ? 'Skill 已有新版，请刷新清单后再试。'
        : status === 403 ? '当前账号没有管理此 Skill 的权限。' : '未能确认状态，请稍后重试。'
  } finally {
    pending.value = false
  }
}

onBeforeUnmount(() => controller.abort())
</script>

<style scoped>
.skill-status { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.status-label { border-radius: 999px; padding: 3px 9px; background: var(--bento-tint); color: var(--c-ink-2); }
.status-label[data-enabled="true"] { background: var(--c-green-bg); color: var(--c-green); }
.skill-status p { flex-basis: 100%; margin: 0; color: var(--c-red); }
</style>
