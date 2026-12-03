<template>
  <section class="skill-import bento-card" aria-labelledby="skill-import-title">
    <header>
      <h2 id="skill-import-title">导入 Skill <span class="pro-tag">专业版</span></h2>
      <p>选择不超过 128 KB 的 UTF-8 Markdown 文件。文件开头需包含名称（name）和说明（description）。</p>
    </header>

    <div v-if="!owner || access !== 'allowed'" class="import-access bento-inset">
      <template v-if="!owner">
        <p v-if="session.status === 'checking' || session.status === 'idle'" role="status">正在确认账号…</p>
        <template v-else>
          <p>登录后可查看账号的导入权益。</p>
          <RouterLink class="action-button" :to="{ name: 'Account', query: { from: 'skills' } }">
            <AppIcon name="user" /> 前往登录
          </RouterLink>
        </template>
      </template>
      <p v-else-if="access === 'loading'" role="status">正在读取导入权益…</p>
      <template v-else-if="access === 'locked'">
        <p>导入 Skill 需要专业版权益。</p>
        <RouterLink class="action-button" :to="{ name: 'Plans' }"><AppIcon name="spark" /> 查看专业版</RouterLink>
      </template>
      <template v-else>
        <p role="status">{{ access === 'unavailable' ? '导入服务尚未接通，仍可在本地预览文件。' : '暂时无法读取导入权益。' }}</p>
        <button type="button" class="action-button" @click="load"><AppIcon name="refresh" /> 重试</button>
      </template>
    </div>

    <form class="import-form" @submit.prevent="submit">
      <div class="import-actions">
        <input ref="fileInput" type="file" hidden accept=".md,text/markdown" @change="pickFile" />
        <button type="button" class="action-button" :disabled="uploading" @click="fileInput?.click()">
          <AppIcon name="report" /> {{ preview ? '更换文件' : '选择 Markdown 文件' }}
        </button>
        <button type="submit" class="action-button action-button--primary"
          :disabled="!preview || access !== 'allowed' || uploading || reading">
          <AppIcon name="upload" /> {{ uploading ? '正在导入…' : '确认导入' }}
        </button>
      </div>
      <p v-if="reading" role="status">正在读取文件…</p>
      <div v-if="preview" class="import-preview bento-inset">
        <strong>{{ preview.file.name }}</strong>
        <pre tabindex="0" aria-label="文件内容预览">{{ preview.text }}</pre>
      </div>
      <p v-if="error" class="import-error" role="alert">{{ error }}</p>
      <p v-if="notice" class="import-notice" role="status">{{ notice }}</p>
    </form>

    <div v-if="items.length" class="import-history">
      <h3>我的导入</h3>
      <button type="button" class="action-button" :disabled="uploading || access === 'loading'" @click="load">
        <AppIcon name="refresh" /> 刷新导入清单
      </button>
      <ul>
        <li v-for="item in items" :key="item.id" class="bento-inset">
          <strong>{{ item.name }}</strong>
          <p>{{ item.description }}</p>
          <small>{{ item.original_filename }}</small>
          <SkillStatusControl v-if="item.lifecycle" :skill="item.lifecycle" :name="item.name"
            scope="personal" :can-manage="canManage" @updated="updateLifecycle" />
        </li>
      </ul>
    </div>
    <p v-else-if="access === 'allowed'" class="history-empty">当前账号还没有导入的 Skill。</p>
  </section>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { RouterLink } from 'vue-router'
import { ApiError } from '@/api/client'
import { getSkillImports, importSkill, type ImportedSkill, type SkillLifecycle } from '@/api/endpoints/skills'
import AppIcon from '@/components/common/AppIcon.vue'
import { useSessionStore } from '@/stores/session'
import SkillStatusControl from './SkillStatusControl.vue'

const { owner } = defineProps<{ owner?: string }>()
const session = useSessionStore()
const controller = new AbortController()
const access = ref<'loading' | 'allowed' | 'locked' | 'unavailable' | 'error'>('loading')
const items = ref<ImportedSkill[]>([])
const canManage = ref(false)
const fileInput = ref<HTMLInputElement>()
const preview = shallowRef<{ file: File; text: string }>()
const reading = ref(false)
const uploading = ref(false)
const error = ref('')
const notice = ref('')
let fileVersion = 0

function validItem(item: ImportedSkill): boolean {
  return typeof item?.id === 'string' && !!item.id && typeof item.name === 'string'
    && typeof item.description === 'string' && typeof item.original_filename === 'string'
}

async function load(): Promise<void> {
  if (!owner) return
  access.value = 'loading'
  try {
    const response = await getSkillImports(controller.signal)
    if (typeof response?.can_import !== 'boolean' || !Array.isArray(response.items) || !response.items.every(validItem)) {
      throw new Error('Invalid imported Skill catalog')
    }
    if (controller.signal.aborted) return
    items.value = response.items
    canManage.value = response.can_manage === true
    access.value = response.can_import ? 'allowed' : 'locked'
  } catch (cause) {
    if (controller.signal.aborted) return
    const status = cause instanceof ApiError ? cause.status : 0
    access.value = [404, 501].includes(status) ? 'unavailable' : status === 403 ? 'locked' : 'error'
  }
}

function updateLifecycle(lifecycle: SkillLifecycle): void {
  items.value = items.value.map((item) => item.lifecycle?.id === lifecycle.id ? { ...item, lifecycle } : item)
}

async function pickFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  const version = ++fileVersion
  preview.value = undefined
  notice.value = ''
  error.value = ''
  reading.value = false
  if (!/\.md$/i.test(file.name) || !file.size || file.size > 128 * 1024) {
    error.value = '请选择非空的 .md 文件，大小不能超过 128 KB。'
    return
  }
  reading.value = true
  try {
    const contents = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
    if (!contents.trim() || contents.includes('\0')) throw new Error('Invalid text')
    if (version === fileVersion && !controller.signal.aborted) preview.value = { file, text: contents }
  } catch {
    if (version === fileVersion && !controller.signal.aborted) error.value = '文件无法读取，请使用非空的 UTF-8 Markdown 文件。'
  } finally {
    if (version === fileVersion) reading.value = false
  }
}

async function submit(): Promise<void> {
  if (!owner || session.user?.id !== owner || access.value !== 'allowed' || !preview.value || uploading.value) return
  uploading.value = true
  error.value = ''
  notice.value = ''
  try {
    const result = await importSkill(preview.value.file, controller.signal)
    if (!result || !validItem(result.item)) throw new Error('Invalid import response')
    if (controller.signal.aborted) return
    items.value = [result.item, ...items.value.filter((item) => item.id !== result.item.id)]
    preview.value = undefined
    notice.value = `已导入 ${result.item.name}。`
  } catch (cause) {
    if (controller.signal.aborted) return
    const status = cause instanceof ApiError ? cause.status : 0
    if (status === 403) access.value = 'locked'
    if ([404, 501].includes(status)) access.value = 'unavailable'
    error.value = status === 409 ? '当前账号已导入过这个 Skill。'
      : status === 413 ? '文件超出导入大小限制。'
      : status === 422 ? '文件格式有误。请检查 Markdown 开头是否有 name 和 description。'
      : status === 401 ? '登录状态已失效，请重新登录。'
      : status === 403 ? '当前账号没有导入权限。' : '未能确认导入，请刷新列表后再试。'
  } finally {
    uploading.value = false
  }
}

onMounted(load)
onBeforeUnmount(() => controller.abort())
</script>

<style scoped>
.skill-import { display: grid; gap: var(--sp-4); padding: var(--bento-padding); min-width: 0; }
h2, h3, p, pre { margin: 0; overflow-wrap: anywhere; }
h2 { color: var(--c-ink); font-size: var(--fs-section); }
h3 { color: var(--c-ink); font-size: 15px; }
header p, .import-access p, .history-empty, small { color: var(--c-ink-2); }
.pro-tag { display: inline-block; vertical-align: middle; margin-inline-start: 6px; padding: 3px 9px; border-radius: 99px; background: var(--c-selected); color: var(--c-primary); font-size: 12px; }
.import-actions, .import-access { display: flex; align-items: center; flex-wrap: wrap; gap: var(--sp-2); }
.import-access { justify-content: space-between; padding: var(--sp-3); }
.import-form, .import-history { display: grid; gap: var(--sp-3); min-width: 0; }
.import-preview, li { min-width: 0; padding: var(--sp-3); overflow-wrap: anywhere; }
pre { margin-block-start: var(--sp-2); max-height: 14rem; overflow: auto; white-space: pre-wrap; color: var(--c-ink-2); font-size: 13px; }
ul { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 18rem), 1fr)); gap: var(--sp-2); margin: 0; padding: 0; list-style: none; }
.import-error { color: var(--c-red); }
.import-notice { color: var(--c-green); }
@media (prefers-reduced-motion: no-preference) {
  .skill-import { animation: panel-arrival var(--motion-enter); }
}
</style>
