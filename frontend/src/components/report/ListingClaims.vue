<template>
  <section class="claims" aria-label="上架主张证据">
    <header>
      <h3><AppIcon name="link" />上架主张证据 <small v-if="snapshot && !stale">Listing v{{ snapshot.listing_version }}</small></h3>
      <button v-if="visible.length && !stale" type="button" class="locate" :disabled="uploading"
        :aria-describedby="noticeId" @click="picker?.click()">
        <AppIcon name="search" />{{ uploading ? '定位中…' : original ? '更换原件' : '定位原件' }}
      </button>
      <input ref="picker" type="file" hidden aria-label="选择对照原件" accept=".pdf,.xlsx,.csv,.tsv" @change="locate" />
    </header>
    <p v-if="loading" role="status">正在比对上架文案和提交资料…</p>
    <p v-else-if="stale" role="alert">当前正文与证据版本不同，请刷新报告后再查看。</p>
    <p v-else-if="error" role="alert">{{ error }} <button type="button" @click="retry++">重试读取</button></p>
    <p v-else-if="!visible.length">未定位到明确的容量、钢材牌号、重量或保温保冷时长。请人工检查其他主张。</p>
    <template v-else>
      <div class="claim-grid" aria-label="选择主张查看证据">
        <button v-for="(claim, index) in visible" :key="claim.kind + claim.value" type="button"
          class="claim" :data-kind="claim.kind" :data-status="claim.status" :aria-expanded="selected === index"
          :aria-controls="selected === index ? detailId : undefined" @click="selected = selected === index ? -1 : index">
          <span>{{ claim.label }} <strong>{{ claim.value }}</strong></span>
          <span class="status">{{ labels[claim.status] }}
            <span v-if="matches(claim).length"> · 原件定位待核</span>
          </span>
          <AppIcon name="chevron" />
        </button>
      </div>
      <p v-if="snapshot?.truncated">仅列出前 {{ visible.length }} 项，其他主张请人工核对。</p>
      <div v-if="active" :id="detailId" class="claim-detail">
        <div class="comparison">
          <div><h4>Listing 原文 · 第 {{ active.line_no }} 行</h4><blockquote>{{ active.quote }}</blockquote></div>
          <div>
            <h4>提交资料 · {{ labels[active.status] }}</h4>
            <p v-if="!active.sources.length">未找到可对照的录入值。</p>
            <blockquote v-for="(source, i) in active.sources" :key="i">
              <small>{{ fields[source.field] }}</small>{{ source.quote }}
            </blockquote>
          </div>
        </div>
        <div v-if="original" class="file-facts">
          <h4>{{ candidates.length ? '原件定位待核' : '本文件未定位到同类同值' }} · {{ original.name }}</h4>
          <blockquote v-for="(hit, i) in candidates" :key="i"><small>{{ hit.location }}</small>{{ hit.quote }}</blockquote>
          <p v-if="candidates.length">仅定位同值文字，请核对 SKU、部件和上下文。不能据此认定原件真实或主张成立。</p>
          <p v-if="original.truncated">长文件可能未完整解析，请查阅原件。</p>
        </div>
        <p class="gap"><strong>还缺什么</strong>{{ active.gap }}</p>
      </div>
      <div v-if="original" class="file-state" role="status">
        <span>当前原件：{{ original.name }} · {{ locatedCount }} 项定位待核</span>
        <button type="button" @click="original = undefined">清除定位</button>
      </div>
      <p v-if="fileError" role="alert">{{ fileError }}</p>
      <p :id="noticeId" class="privacy">点击主张查看出处。自报不等于已核验。文字版 PDF、XLSX、CSV 或 TSV（≤8 MB）发送至当前罗盘服务临时解析；不调用模型，不写入报告。</p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef, useId, watch } from 'vue'
import { ApiError } from '@/api/client'
import { loadListingClaims, locateListingClaims, type ListingClaim, type ListingClaims, type FileCandidates } from '@/api/endpoints/listingClaims'
import AppIcon from '@/components/common/AppIcon.vue'

const props = defineProps<{ taskId: string; content: string; version?: number }>()
const fields = { params: '产品参数', product: '产品名称', selling_points: '产品卖点' }
const labels = { self_reported: '工厂自报', missing: '缺少依据', conflict: '与录入值冲突', ambiguous: '多值待核' }
const detailId = useId()
const noticeId = useId()
const picker = ref<HTMLInputElement>()
const retry = ref(0)
const loading = ref(false)
const error = ref('')
const fileError = ref('')
const uploading = ref(false)
const selected = ref(-1)
const snapshot = shallowRef<ListingClaims>()
const original = shallowRef<FileCandidates & { name: string }>()
const digest = ref('')
const stale = computed(() => {
  const data = snapshot.value
  if (!data) return false
  // On non-HTTPS LAN demos Web Crypto can be unavailable. Require a matching revision in that case.
  return data.task_id !== props.taskId || (digest.value ? digest.value !== data.content_sha256 : props.version !== data.listing_version)
    || (props.version != null && props.version !== data.listing_version)
})
const visible = computed(() => snapshot.value?.claims ?? [])
const active = computed(() => visible.value[selected.value])
function matches(claim: ListingClaim) {
  return original.value?.matches.filter(hit => hit.kind === claim.kind && hit.value === claim.value) ?? []
}
const candidates = computed(() => active.value ? matches(active.value) : [])
const locatedCount = computed(() => visible.value.filter(item => matches(item).length).length)
let upload: AbortController | undefined

async function checksum(text: string): Promise<string> {
  if (!globalThis.crypto?.subtle) return ''
  const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text))
  return Array.from(new Uint8Array(bytes), value => value.toString(16).padStart(2, '0')).join('')
}

watch([() => props.taskId, () => props.content, retry], async ([taskId, content], _before, onCleanup) => {
  const request = new AbortController()
  onCleanup(() => { request.abort(); upload?.abort() })
  snapshot.value = undefined
  original.value = undefined
  selected.value = -1
  error.value = fileError.value = ''
  uploading.value = false
  loading.value = true
  try {
    const [result, hash] = await Promise.all([loadListingClaims(taskId, request.signal), checksum(content)])
    if (request.signal.aborted) return
    if (!Array.isArray(result.claims) || !result.content_sha256) throw new Error('Invalid snapshot')
    digest.value = hash
    snapshot.value = result
    if (result.claims.length && result.claims[0].status !== 'self_reported') selected.value = 0
  } catch {
    if (!request.signal.aborted) error.value = '暂时无法读取主张证据，仍可查看正文。'
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
}, { immediate: true })

async function locate(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  const data = snapshot.value
  if (!file || !data || stale.value || uploading.value) return
  fileError.value = ''
  original.value = undefined
  const format = file.name.toLowerCase().match(/\.(pdf|csv|tsv|xlsx)$/)?.[1]
  if (!format || file.size > 8 * 1024 * 1024 || file.size === 0) {
    fileError.value = '请选择不超过 8 MB 的非空文字版 PDF、XLSX、CSV 或 TSV。'
    return
  }
  const request = new AbortController()
  upload = request
  uploading.value = true
  try {
    const result = await locateListingClaims(data, file, format, request.signal)
    if (request.signal.aborted || snapshot.value !== data || stale.value) return
    if (result.task_id !== data.task_id || result.content_sha256 !== data.content_sha256
      || result.listing_version !== data.listing_version || !Array.isArray(result.matches)) throw new Error('Invalid match')
    original.value = { ...result, name: file.name }
    if (!active.value) selected.value = Math.max(0, visible.value.findIndex(claim => matches(claim).length))
  } catch (cause) {
    if (!request.signal.aborted) fileError.value = cause instanceof ApiError ? cause.message : '定位失败，请重新选择文件。'
  } finally {
    if (!request.signal.aborted) uploading.value = false
  }
}
</script>

<style scoped>
.claims { container-type: inline-size; min-width: 0; line-height: 1.55; overflow-wrap: anywhere; color: var(--glacier-ink); }
.claims :is(h3, h4, p, blockquote) { margin: 0; }
.claims header, .file-state, .claims h3, .locate { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
.claims header, .file-state { justify-content: space-between; gap: 4px 12px; }
.claims h3 { font-size: 16px; color: var(--c-rail); }
.claims h3 small { margin-left: 4px; font-size: 12px; color: var(--c-ink-2); font-weight: 500; }
.claims p, .file-state { font-size: 13px; color: var(--c-ink-2); }
.claims button {
  appearance: none; border: 0; font: inherit; font-size: 13px; font-weight: 650; color: var(--c-primary);
  background: transparent; cursor: pointer; padding: 5px; border-radius: 8px;
}
.claims button:hover { text-decoration: underline; }
.claims button:focus-visible { outline: 2px solid var(--c-primary); outline-offset: 2px; }
.claims button:disabled { opacity: .65; cursor: progress; }
.claims .locate { padding: 7px 10px; border: 1px solid var(--c-selected-line); background: var(--c-white); }
.claim-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(150px, 100%), 1fr)); gap: 8px; margin-top: 8px; }
.claims .claim {
  position: relative; padding: 10px 25px 10px 12px; min-width: 0; border: 1px solid var(--c-line);
  display: grid; gap: 3px; align-content: start; text-align: left; background: var(--c-white); font-weight: 500;
}
.claims .claim:hover, .claims .claim[aria-expanded="true"] {
  border-color: var(--glacier-deep); background: var(--glacier-wash); text-decoration: none;
}
.claim strong { font-size: 15px; margin-left: 3px; color: var(--glacier-ink); }
.claim .app-icon { position: absolute; right: 7px; top: calc(50% - 8px); }
.claim[aria-expanded="true"] .app-icon { rotate: 90deg; }
.claim .status { font-size: 12px; color: var(--c-ink-2); }
.claim:not([data-status="self_reported"]) .status { color: var(--c-red); font-weight: 650; }
.claim-detail { border-radius: 12px; border: 1px solid var(--c-selected-line); margin-top: 9px; padding: 12px 14px; background: var(--c-white); }
.comparison { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px 20px; }
.claims h4 { font-size: 13px; color: var(--c-ink-2); font-weight: 550; }
.claims blockquote { font-size: 14px; margin-top: 3px; font-weight: 600; }
.claims blockquote small { margin-right: 8px; font-weight: 550; color: var(--c-primary); }
.claims .file-facts { padding: 9px 11px; border-left: 3px solid var(--glacier-deep); background: var(--glacier-wash); margin-top: 10px; }
.file-facts h4 { color: var(--c-rail); font-weight: 700; }
.claims .file-facts p { margin-top: 4px; }
.claims .gap { padding-top: 8px; margin-top: 8px; border-top: 1px solid var(--c-line); }
.gap strong { margin-right: 8px; color: var(--c-yellow); }
.claims .privacy { font-size: 12px; margin-top: 8px; }
.claims [role="alert"] { color: var(--c-red); margin-top: 8px; }
@container (max-width: 510px) {
  .claim-grid, .comparison { grid-template-columns: minmax(0, 1fr); }
  .claim-grid { gap: 5px; }
  .claims .claim { display: flex; align-items: center; justify-content: space-between; gap: 6px; min-height: 44px; flex-wrap: wrap; }
  .claims .claim-detail { padding: 10px; }
  .claims .locate { min-height: 40px; }
}
</style>
