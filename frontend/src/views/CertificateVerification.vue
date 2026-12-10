<template>
  <section class="certificate-page">
    <header class="workspace-header">
      <WorkspaceHeading feature="certificates" title="证书核验">
        <p>识别证书编号，查询可用的官方记录，再人工核对持有人、型号、认证范围和有效期。</p>
      </WorkspaceHeading>
      <a v-if="taskId" class="action-button" :href="'#/report/' + encodeURIComponent(taskId)"><AppIcon name="report" /> 返回来源报告</a>
    </header>

    <div class="workspace-split">
      <div class="stack">
        <section class="panel bento-card" aria-labelledby="certificate-intake-title">
          <h2 id="certificate-intake-title">识别证书</h2>
          <FileDrop ref="certificatePicker" :accept="'.pdf,' + imageFileTypes" title="拖入证书"
            hint="PDF、JPG 或 PNG，最大 20 MB。" :button-label="photo ? '更换文件' : '选择文件'"
            :max-bytes="20 * 1024 * 1024" :disabled="recognizing" :read="importCertificate" />
          <PhotoPicker :model-value="null" photo-label="证书" camera-only :disabled="recognizing" @update:model-value="captureCertificate" />
          <div v-if="photo" class="intake-file bento-inset">
            <img v-if="thumbnail" class="intake-thumbnail" :src="thumbnail" alt="证书预览" />
            <AppIcon v-else name="report" />
            <span class="intake-file-name">{{ photo.name }}</span>
            <span v-if="recognizing" role="status">正在识别…</span>
            <div class="actions">
              <button v-if="recognizing" class="btn" type="button" @click="cancelRecognition">取消识别</button>
              <template v-else>
                <button v-if="!recognizedFields.length" class="btn" type="button" @click="recognize">重新识别</button>
                <button class="btn" type="button" aria-label="移除证书文件" @click="clearCertificate"><AppIcon name="close" /></button>
              </template>
            </div>
          </div>
          <p v-if="recognitionError" class="error" role="alert">{{ recognitionError }}</p>
          <div v-if="recognition" class="subpanel">
            <p v-if="recognition.demo" class="tag">演示识别结果</p>
            <dl v-if="recognizedFields.length" class="details-list">
              <div v-for="field in recognizedFields" :key="field.key">
                <dt>{{ fieldLabels[field.key] }}</dt><dd>{{ field.display }} <small v-if="field.uncertain">需要核对</small></dd>
              </div>
            </dl>
            <p v-else>没有识别到可用资料，可在下方手动填写。</p>
            <ul v-if="recognition.warnings?.length">
              <li v-for="(warning, index) in recognition.warnings" :key="index">{{ warning }}</li>
            </ul>
            <button v-if="recognizedFields.length" class="btn" type="button" @click="applyRecognition">带入空白字段</button>
          </div>
          <p v-if="recognitionNotice" role="status">{{ recognitionNotice }}</p>
        </section>

        <form ref="certificateForm" class="panel bento-card" @submit.prevent="verify">
          <h2>确认查询资料</h2>
          <div class="fields">
            <div class="certificate-field">
              <span>证书类型</span>
              <FieldSelect v-model="certificate.scheme" label="证书类型" :options="schemeOptions" />
            </div>
            <label>证书编号 / FCC ID
              <input id="certificate-number" v-model.trim="certificate.number" class="field-control" maxlength="120" autocomplete="off" placeholder="保留字母、数字与连字符" />
            </label>
            <label>签发机构 <small>可选</small><input v-model.trim="certificate.issuer" class="field-control" maxlength="160" /></label>
            <label>持有人 <small>可选</small><input v-model.trim="certificate.holder" class="field-control" maxlength="160" /></label>
            <label class="full-row">商品型号或认证范围 <small>可选</small><input v-model.trim="certificate.model" class="field-control" maxlength="240" /></label>
            <div class="certificate-field">证面签发日期 <small>可选</small><FieldDate v-model="certificate.issued_on" label="证面签发日期" /></div>
            <div class="certificate-field">证面截止日期 <small>可选</small><FieldDate v-model="certificate.expires_on" label="证面截止日期" /></div>
          </div>
          <p v-if="printedDate" class="subpanel">{{ printedDate }}。联网结果以来源记录为准。</p>
          <div class="actions">
            <button class="btn primary" type="submit" :disabled="!certificate.number || checking || saving">{{ checking ? '正在查询…' : '联网查询' }}</button>
            <button v-if="checking" class="btn" type="button" @click="cancelLookup">取消查询</button>
          </div>
          <p v-if="lookupError" class="error" role="alert">{{ lookupError }}</p>
        </form>
      </div>

      <div class="stack">
        <section class="panel bento-card" aria-labelledby="official-result-title">
          <h2 id="official-result-title">官方记录与时效</h2>
          <div v-if="lookup" class="stack">
            <p v-if="lookup.demo" class="tag">演示结果</p>
            <div class="outcomes">
              <div><small>资料匹配</small><strong>{{ matchLabels[lookup.match] }}</strong></div>
              <div><small>有效状态</small><strong>{{ validityLabels[lookup.validity] }}</strong></div>
            </div>
            <p class="hint">查询时间 {{ formatTime(lookup.checked_at) }}</p>
            <p v-if="lookup.summary">{{ lookup.summary }}</p>
            <p v-if="lookup.match === 'not_found'" class="hint">可向签发机构复核编号、适用范围及记录是否公开。</p>
            <dl v-if="registryFields.length" class="details-list">
              <div v-for="field in registryFields" :key="field.key"><dt>{{ fieldLabels[field.key] }}</dt><dd>{{ field.display }}</dd></div>
            </dl>
            <ul v-if="lookupSources.length" class="source-list">
              <li v-for="(source, index) in lookupSources" :key="index"><a :href="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }}</a></li>
            </ul>
          </div>
          <p v-else-if="checking" class="hint" role="status">正在查询来源记录并核对资料…</p>
          <p v-else-if="!lookupError" class="hint">填写证书编号后可在线查询记录和有效期。</p>
          <div class="subpanel">
            <h3>官方查询入口</h3>
            <ul v-if="portals.length" class="source-list">
              <li v-for="source in portals" :key="source.url"><a :href="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }}</a></li>
            </ul>
            <p v-else>请从签发机构官网确认该证书的查询方式。</p>
            <p v-if="certificate.scheme === 'ce' || certificate.scheme === 'rohs'">请先确认适用的符合性声明、技术文件和产品范围。公告机构目录用于核对机构及其授权范围。</p>
            <p v-if="certificate.scheme === 'management'">请按证书编号或持有人名称查询管理体系认证记录。</p>
          </div>
        </section>

        <form class="panel bento-card" @submit.prevent="recordReview">
          <h2>人工复核</h2>
          <p class="hint">沿官方链接核对原始资料，再记录本次复核结论。</p>
          <fieldset class="checklist">
            <legend>已核对项目</legend>
            <label v-for="item in manualChecks" :key="item.key"><input v-model="review.checked_fields" type="checkbox" :value="item.key" /> {{ item.label }}</label>
          </fieldset>
          <div class="certificate-field">
            <span>人工结论</span>
            <FieldSelect v-model="review.outcome" label="人工结论" :options="reviewOptions" />
          </div>
          <label>依据链接 <small>可选</small><input v-model.trim="review.source_url" class="field-control" maxlength="2048" type="url" placeholder="签发机构或监管机构的 HTTPS 链接" /></label>
          <label>复核说明 <small>可选</small><textarea v-model.trim="review.note" class="field-control" rows="3" maxlength="1000" placeholder="记录证书范围、差异或向签发机构核实的情况" /></label>
          <div class="actions">
            <button class="btn primary" type="submit" :disabled="saving">{{ saving ? '正在提交…' : '记录复核' }}</button>
            <button v-if="recordText" class="btn" type="button" @click="copyReview">复制复核记录</button>
          </div>
          <p v-if="reviewError" class="error" role="alert">{{ reviewError }}</p>
          <p v-if="reviewNotice" role="status">{{ reviewNotice }}</p>
          <textarea v-if="showReviewText" class="field-control" :value="recordText" rows="6" readonly aria-label="复核记录原文" />
        </form>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import WorkspaceHeading from '@/components/common/WorkspaceHeading.vue'
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError } from '@/api/client'
import {
  lookupCertificate, recognizeCertificate, saveCertificateReview, type CertificateFields, type CertificateLookup, type CertificateReview,
} from '@/api/endpoints/certificates'
import AppIcon from '@/components/common/AppIcon.vue'
import FileDrop from '@/components/common/FileDrop.vue'
import { imageFileTypes } from '@/api/endpoints/fileIntake'
import FieldDate from '@/components/common/FieldDate.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import PhotoPicker from '@/components/common/PhotoPicker.vue'
import { usePhotoRecognition } from '@/composables/usePhotoRecognition'
import { certificateSchemes, httpsEvidence, matchLabels, officialSources, validityLabels } from '@/data/certificates'

const props = defineProps<{ report?: unknown }>()
const taskId = computed(() => typeof props.report === 'string' ? props.report.trim() : '')
const context = computed(() => taskId.value ? { task_id: taskId.value } : undefined)
const certificate = reactive<CertificateFields>({ scheme: 'other', number: '', issuer: '', holder: '', model: '', issued_on: '', expires_on: '' })
const fieldLabels: Record<keyof CertificateFields, string> = {
  scheme: '证书类型', number: '编号', issuer: '签发机构', holder: '持有人', model: '型号或范围', issued_on: '签发日期', expires_on: '截止日期',
}
const manualChecks = [
  { key: 'number', label: '编号' }, { key: 'holder', label: '持有人' },
  { key: 'model_scope', label: '型号和适用范围' }, { key: 'validity', label: '有效状态' },
] as const
const manualLabels = { consistent: '已查资料一致', inconsistent: '发现不一致', inconclusive: '材料不足，待复核' }
const schemeOptions = (Object.keys(certificateSchemes) as CertificateFields['scheme'][])
  .map((value) => ({ value, label: certificateSchemes[value] }))
const reviewOptions = (['inconclusive', 'consistent', 'inconsistent'] as const)
  .map((value) => ({ value, label: manualLabels[value] }))
const review = reactive<Pick<CertificateReview, 'outcome' | 'checked_fields' | 'source_url' | 'note'>>({
  outcome: 'inconclusive', checked_fields: [], source_url: '', note: '',
})
const { photo, result: recognition, busy: recognizing, error: recognitionError, run: recognize, cancel: cancelRecognition } =
  usePhotoRecognition(recognizeCertificate, '当前服务尚未接通证书识别。请手动填入证书资料。', '证书')
const thumbnail = ref('')
watch(photo, (file, _, onCleanup) => {
  const url = file?.type.startsWith('image/') && typeof URL.createObjectURL === 'function' ? URL.createObjectURL(file) : ''
  thumbnail.value = url
  if (url) onCleanup(() => URL.revokeObjectURL(url))
})
const certificatePicker = ref<InstanceType<typeof FileDrop>>()
const certificateForm = ref<HTMLFormElement>()
const recognitionNotice = ref('')
const lookup = shallowRef<CertificateLookup>()
const checking = ref(false)
const lookupError = ref('')
const saving = ref(false)
const reviewError = ref('')
const reviewNotice = ref('')
const recordText = ref('')
const showReviewText = ref(false)
let lookupRequest: AbortController | undefined
let reviewRequest: AbortController | undefined

function displayFields(fields?: Partial<CertificateFields> | null, uncertain: (keyof CertificateFields)[] = []) {
  return (Object.keys(fieldLabels) as (keyof CertificateFields)[]).flatMap((key) => {
    const value = fields?.[key]
    if (typeof value !== 'string' || !value.trim()) return []
    const display = key === 'scheme'
      ? (Object.prototype.hasOwnProperty.call(certificateSchemes, value.trim()) ? certificateSchemes[value.trim() as CertificateFields['scheme']] : '')
      : value.trim()
    return display ? [{ key, value: value.trim(), display, uncertain: uncertain.includes(key) }] : []
  })
}

const recognizedFields = computed(() => displayFields(recognition.value?.fields, recognition.value?.uncertain))
const registryFields = computed(() => displayFields(lookup.value?.record))
const portals = computed(() => officialSources[certificate.scheme] ?? [])
const lookupSources = computed(() => (lookup.value?.sources ?? []).flatMap((source) => {
  const url = httpsEvidence(source.url)
  return url ? [{ url, title: source.title || new URL(url).hostname }] : []
}))
const printedDate = computed(() => {
  const today = new Date().toLocaleDateString('sv-SE')
  const { issued_on: issued, expires_on: expiry } = certificate
  if (issued && expiry && issued > expiry) return '证面日期顺序异常，请核对'
  if (issued && issued > today) return '按证面日期尚未生效'
  if (!expiry) return ''
  return expiry < today ? '证面截止日期已过' : expiry === today ? '证面截止日期为今天' : '证面截止日期尚未到达'
})

function formatTime(value: string): string {
  const time = new Date(value)
  return Number.isFinite(time.getTime()) ? time.toLocaleString('zh-CN') : '未提供'
}

function choosePhoto(file: File | null): void {
  photo.value = file
  recognitionNotice.value = ''
}

function importCertificate(file: File): void {
  const type = /\.pdf$/i.test(file.name) ? 'application/pdf' : /\.png$/i.test(file.name) ? 'image/png' : 'image/jpeg'
  choosePhoto(file.type === type ? file : new File([file], file.name, { type }))
  void recognize()
}

function captureCertificate(file: File | null): void {
  if (file) importCertificate(file)
}

function clearCertificate(): void {
  choosePhoto(null)
  void nextTick(() => certificatePicker.value?.focus())
}

function applyRecognition(): void {
  let filled = 0
  for (const item of recognizedFields.value) {
    if (item.uncertain) continue
    if (item.key === 'scheme') {
      if (certificate.scheme === 'other' && item.value !== 'other') {
        certificate.scheme = item.value as CertificateFields['scheme']
        filled += 1
      }
      continue
    }
    if (item.key === 'issued_on' || item.key === 'expires_on') {
      const date = /^\d{4}-\d{2}-\d{2}$/.test(item.value) ? new Date(item.value) : undefined
      if (!date || !Number.isFinite(date.getTime()) || date.toISOString().slice(0, 10) !== item.value) continue
    }
    if (!certificate[item.key]) {
      certificate[item.key] = item.value
      filled += 1
    }
  }
  recognitionNotice.value = filled ? `已带入 ${filled} 项，请核对识别值后查询。` : '请根据识别结果手动确认资料。'
}

function cancelLookup(): void {
  lookupRequest?.abort()
  lookupRequest = undefined
  checking.value = false
}

watch([certificate, taskId], () => {
  cancelLookup()
  lookup.value = undefined
  lookupError.value = ''
  reviewRequest?.abort()
  reviewRequest = undefined
  saving.value = false
  review.checked_fields = []
  review.outcome = 'inconclusive'
  reviewError.value = reviewNotice.value = recordText.value = ''
  showReviewText.value = false
}, { flush: 'sync' })

async function verify(): Promise<void> {
  if (!certificate.number || checking.value || saving.value) return
  lookup.value = undefined
  lookupError.value = ''
  const request = new AbortController()
  lookupRequest = request
  checking.value = true
  try {
    const result = await lookupCertificate({ certificate: { ...certificate }, context: context.value }, request.signal)
    if (request.signal.aborted) return
    if (!result || !Object.prototype.hasOwnProperty.call(matchLabels, result.match)
      || !Object.prototype.hasOwnProperty.call(validityLabels, result.validity)) {
      throw new Error('Invalid lookup')
    }
    lookup.value = result
  } catch (error) {
    if (request.signal.aborted) return
    lookupError.value = error instanceof ApiError && [404, 501].includes(error.status)
      ? '当前服务尚未接通联网核验。可使用右侧的官方入口人工查询。'
      : '查询未完成。请重试或通过官方入口人工核对。'
  } finally {
    if (lookupRequest === request) checking.value = false
  }
}

async function recordReview(): Promise<void> {
  if (saving.value) return
  reviewNotice.value = reviewError.value = ''
  if (certificateForm.value && !certificateForm.value.reportValidity()) {
    reviewError.value = '请先更正证面日期。'
    return
  }
  if (!certificate.number && !certificate.holder) {
    reviewError.value = '请填写证书编号或持有人，便于识别这次复核。'
    return
  }
  if ((review.source_url && !httpsEvidence(review.source_url)) || (!review.source_url && !review.note)) {
    reviewError.value = '请提供有效的 HTTPS 依据链接或填写复核说明。'
    return
  }
  const snapshot: CertificateReview = {
    certificate: { ...certificate }, context: context.value,
    lookup_id: lookup.value?.demo ? undefined : lookup.value?.id || undefined,
    ...review, checked_fields: [...review.checked_fields],
  }
  const lines = [
    '人工证书复核记录',
    ...displayFields(snapshot.certificate).map(({ key, display }) => `${fieldLabels[key]}：${display}`),
    `人工结论：${manualLabels[snapshot.outcome]}`,
    `已核对项目：${manualChecks.filter(({ key }) => snapshot.checked_fields.includes(key)).map(({ label }) => label).join('、') || '未选择'}`,
    ...(snapshot.source_url ? [`依据：${snapshot.source_url}`] : []),
    ...(snapshot.note ? [`说明：${snapshot.note}`] : []),
  ]
  recordText.value = [...lines, `记录时间：${formatTime(new Date().toISOString())}`].join('\n')
  showReviewText.value = false
  const request = new AbortController()
  reviewRequest = request
  saving.value = true
  try {
    const saved = await saveCertificateReview(snapshot, request.signal)
    if (!request.signal.aborted && saved?.id) {
      recordText.value = [...lines, `保存时间：${formatTime(saved.created_at)}`, `记录号：${saved.id}`].join('\n')
      reviewNotice.value = '人工复核已保存。'
    } else if (!request.signal.aborted) throw new Error('Missing review ID')
  } catch {
    if (!request.signal.aborted) reviewNotice.value = '记录已整理，可复制留存。本次未保存到服务器。'
  } finally {
    if (reviewRequest === request) saving.value = false
  }
}

async function copyReview(): Promise<void> {
  if (!recordText.value) return
  try {
    await navigator.clipboard.writeText(recordText.value)
    showReviewText.value = true
  } catch {
    showReviewText.value = true
  }
}

onBeforeUnmount(() => { lookupRequest?.abort(); reviewRequest?.abort() })
</script>

<style scoped>
.stack,.panel { display:grid; gap:var(--sp-3); min-width:0; }
h1,h2,h3,p,ul,dl,dd { margin:0; overflow-wrap:anywhere; }
h2 { font-size:var(--fs-section); line-height:var(--lh-section); }
h3 { font-size:var(--fs-body); }
.panel { padding:var(--sp-4);  align-content:start; }
.intake-file { display:flex; align-items:center; flex-wrap:wrap; gap:var(--sp-2); min-width:0; padding:var(--sp-2) var(--sp-3); }
.intake-file-name { flex:1 1 150px; min-width:0; overflow-wrap:anywhere; }
.intake-file > .app-icon { color:var(--c-primary); }
.intake-thumbnail { width:44px; height:44px; flex:none; object-fit:contain; border-radius:var(--r-control); background:var(--c-card); }
.intake-file > [role="status"] { color:var(--c-ink-2); }
.fields,.outcomes { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:var(--sp-3); }
.full-row { grid-column:1 / -1; }
label,.certificate-field { display:grid; gap:var(--sp-1); min-width:0; font-weight:650; }
small,.hint,.subpanel,dt { color:var(--c-ink-2); }
label small,.certificate-field small { font-weight:400; }
.outcomes > div,.subpanel { display:grid; gap:var(--sp-1); padding:var(--sp-3); border-radius:var(--r-control); background:var(--c-bg); }
.outcomes strong { color:var(--c-ink); }
.details-list { display:grid; gap:var(--sp-1); }
.details-list > div { display:grid; grid-template-columns:minmax(90px,.5fr) minmax(0,1fr); gap:var(--sp-2); }
.actions,.checklist { display:flex; align-items:center; flex-wrap:wrap; gap:var(--sp-2); }
.checklist { margin:0; padding:0; border:0; }
.checklist label { display:flex; align-items:center; min-height:var(--h-control); }
.checklist input { accent-color:var(--c-primary); }
.source-list { padding-inline-start:var(--sp-6); }
.source-list a { display:inline-flex; align-items:center; min-height:var(--h-control); color:var(--c-primary); }
.btn { justify-self:start; min-height:var(--h-control); padding-inline:var(--sp-3); border:1px solid var(--c-line); border-radius:var(--r-control); background:var(--c-card); color:var(--c-primary); font:inherit; cursor:pointer; }
.primary { background:var(--c-primary); color:var(--c-card); border-color:var(--c-primary); font-weight:650; }
.btn:disabled { background:var(--c-disabled); color:var(--c-ink-2); border-color:var(--c-line); cursor:default; }
.error { color:var(--c-red); }
.tag { justify-self:start; padding-inline:var(--sp-2); border-radius:var(--r-control); background:var(--c-yellow-bg); color:var(--c-yellow); }
:is(input,select,textarea,summary,button,a):focus-visible { outline:none; box-shadow:var(--focus-ring); }
@media(max-width:400px) { .fields { grid-template-columns:minmax(0,1fr); } }
</style>
