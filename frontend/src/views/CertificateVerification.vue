<template>
  <section class="certificate-page tool-workbench">
    <PageHeader feature="certificates" title="证书核验">
      <p>识别证书编号，查询可用的官方记录，再人工核对持有人、型号、认证范围和有效期。</p>
      <template #actions>
        <RouterLink v-if="props.project && taskId" class="action-button" :to="{ name: 'ProductProject', params: { taskId } }">返回商品项目</RouterLink>
        <a v-else-if="taskId" class="action-button" :href="'#/report/' + encodeURIComponent(taskId)"><AppIcon name="report" /> 返回来源报告</a>
      </template>
    </PageHeader>

    <div v-if="props.project && taskId" class="tool-head tool-panel">
      <strong>当前商品项目{{ projectTitle ? ' · ' + projectTitle : '' }}</strong>
      <p>{{ projectTitle ? '已保存的复核记录将关联当前报告。' : '保存时由服务端校验来源报告权限。' }}</p>
    </div>
    <nav class="certificate-steps" aria-label="证书核验步骤">
      <button v-for="(step, index) in steps" :key="step.key" type="button"
        :aria-current="currentStep === step.key ? 'step' : undefined" :aria-controls="'certificate-' + step.key"
        @click="showStep(step.key)">
        <span class="step-number">{{ index + 1 }}</span>
        <span><strong>{{ step.label }}</strong><small>{{ step.status }}</small></span>
      </button>
    </nav>
    <div v-show="currentStep === 'recognition'" id="certificate-recognition" class="tool-split">
      <div class="stack">
        <section class="panel tool-panel" aria-labelledby="certificate-intake-title">
          <h2 id="certificate-intake-title">识别证书</h2>
          <PhotoPicker ref="certificatePicker" :model-value="photo" photo-label="证书" title="拖入证书"
            hint="PDF、JPG 或 PNG，最大 20 MB。" document-types=".pdf" :document-max-bytes="20 * 1024 * 1024"
            :read-document="importCertificate" hide-selection :disabled="recognizing" @update:model-value="captureCertificate">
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
          </PhotoPicker>
          <p v-if="recognitionError" class="error" role="alert">{{ recognitionError }}</p>
          <div class="tool-actions">
            <button class="tool-cta" type="button" :disabled="recognizing" @click="showStep('lookup', true)">
              {{ photo ? '继续核验信息' : '手动填写证书信息' }}
            </button>
          </div>
        </section>
      </div>
      <section class="panel tool-panel" aria-labelledby="certificate-preview-title">
        <div class="tool-head">
          <h2 id="certificate-preview-title">原件与 OCR 识别</h2>
          <span class="tool-status" role="status" :data-tone="recognitionStatus.tone">{{ recognitionStatus.label }}</span>
        </div>
        <div v-if="photo" class="source-preview">
          <img v-if="thumbnail" :src="thumbnail" alt="证书原件" />
          <div v-else class="file-preview">
            <AppIcon name="report" />
            <strong>{{ photo.name }}</strong>
            <a v-if="originalUrl" class="action-button" :href="originalUrl" target="_blank" rel="noopener noreferrer">打开 PDF 原件</a>
          </div>
        </div>
        <div v-else class="tool-empty"><h3>等待证书文件</h3><p class="tool-muted">上传证书后可预览原件，对照识别字段再进行核验。</p></div>
          <div v-if="recognition" class="recognition-data">
            <p v-if="recognition.demo" class="tag">演示识别结果</p>
            <dl v-if="recognizedFields.length" class="details-list">
              <div v-for="field in recognizedFields" :key="field.key">
                <dt>{{ fieldLabels[field.key] }}</dt><dd>{{ field.display }} <small v-if="field.uncertain" class="tool-status" data-tone="warning">需要核对</small></dd>
              </div>
            </dl>
            <p v-else>没有识别到可用资料，可在信息核验阶段手动填写。</p>
            <p v-if="missingFields.length" class="hint">未识别字段：{{ missingFields.join('、') }}</p>
            <p class="hint">识别接口标记需核对字段，未提供数值置信度。</p>
            <ul v-if="recognition.warnings?.length">
              <li v-for="(warning, index) in recognition.warnings" :key="index">{{ warning }}</li>
            </ul>
            <button v-if="recognizedFields.length" class="btn" type="button" @click="applyRecognition">带入空白字段</button>
          </div>
          <p v-if="recognitionNotice" role="status">{{ recognitionNotice }}</p>
      </section>
    </div>

    <div v-show="currentStep === 'lookup'" id="certificate-lookup" class="tool-split">
        <form ref="certificateForm" class="panel tool-panel" @submit.prevent="verify">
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
            <div class="certificate-field">证面到期日期 <small>可选</small><FieldDate v-model="certificate.expires_on" label="证面到期日期" /></div>
          </div>
          <p v-if="recognitionNotice" class="hint" role="status">{{ recognitionNotice }}</p>
          <p v-if="printedDate" class="subpanel">{{ printedDate }}。联网结果以来源记录为准。</p>
          <div class="actions">
            <button class="tool-cta" type="submit" :disabled="!certificate.number || checking || saving">{{ checking ? '正在查询…' : '联网查询' }}</button>
            <button v-if="checking" class="btn" type="button" @click="cancelLookup">取消查询</button>
          </div>
          </form>
        <section class="panel tool-panel" aria-labelledby="official-result-title">
          <div class="tool-head">
            <h2 id="official-result-title">官方记录与时效</h2>
            <span class="tool-status" role="status" :data-tone="officialStatus.tone">{{ officialStatus.label }}</span>
          </div>
          <div v-if="lookup" class="stack">
            <p v-if="lookup.demo" class="tag">演示结果</p>
            <div v-if="!lookup.demo" class="outcomes">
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
          <p v-else-if="lookupError" class="error" role="alert">{{ lookupError }}</p>
          <p v-else class="hint">先填写证书编号。若官方数据源未接入，请从下方官方入口人工查询。</p>
          <div class="subpanel">
            <h3>官方查询入口</h3>
            <ul v-if="portals.length" class="source-list">
              <li v-for="source in portals" :key="source.url"><a :href="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }}</a></li>
            </ul>
            <p v-else>请从签发机构官网确认该证书的查询方式。</p>
            <p v-if="certificate.scheme === 'ce' || certificate.scheme === 'rohs'">请先确认适用的符合性声明、技术文件和产品范围。公告机构目录用于核对机构及其授权范围。</p>
            <p v-if="certificate.scheme === 'management'">请按证书编号或持有人名称查询管理体系认证记录。</p>
          </div>
          <button class="action-button" type="button" @click="showStep('review', true)">进入人工复核 <AppIcon name="arrow" /></button>
        </section>
    </div>

    <div v-show="currentStep === 'review'" id="certificate-review" class="tool-split">
        <form class="panel tool-panel" @submit.prevent="recordReview">
          <h2>人工复核</h2>
          <p class="hint">沿官方链接核对原始资料，再记录本次复核结论。</p>
          <fieldset class="checklist">
            <legend>逐项核对</legend>
            <div v-for="item in manualChecks" :key="item.key" class="review-check">
              <label :for="'review-' + item.key">{{ item.label }}</label>
              <FieldSelect :model-value="reviewChecks[item.key]" :input-id="'review-' + item.key" :label="item.label"
                :options="checkOptions" :disabled="saving" @update:model-value="setReviewCheck(item.key, $event)" />
            </div>
          </fieldset>
          <div class="certificate-field">
            <span>人工结论</span>
            <FieldSelect v-model="reviewOutcome" label="人工结论" :disabled="saving" :options="reviewOptions" />
          </div>
          <label>依据链接 <small>可选</small><input v-model.trim="review.source_url" class="field-control" maxlength="2048" type="url" placeholder="签发机构或监管机构的 HTTPS 链接" /></label>
          <label>复核说明 <small>可选</small><textarea v-model.trim="review.note" class="field-control" rows="3" maxlength="1000" placeholder="记录证书范围、差异或向签发机构核实的情况" /></label>
          <div class="actions">
            <button class="tool-cta" type="submit" :disabled="saving || checking">{{ saving ? '正在提交…' : '记录复核' }}</button>
            <button v-if="recordText" class="btn" type="button" @click="copyReview">复制复核记录</button>
          </div>
          <p v-if="reviewError" class="error" role="alert">{{ reviewError }}</p>
          <p v-if="reviewNotice" role="status">{{ reviewNotice }}</p>
          <textarea v-if="showReviewText" class="field-control" :value="recordText" rows="6" readonly aria-label="复核记录原文" />
        </form>
        <section class="panel tool-panel" aria-labelledby="certificate-summary-title">
          <div class="tool-head"><h2 id="certificate-summary-title">证书核验摘要</h2></div>
          <dl class="summary-list">
            <div><dt>文件识别</dt><dd><span class="tool-status" :data-tone="recognitionStatus.tone">{{ recognitionStatus.label }}</span></dd></div>
            <div><dt>官方查询</dt><dd><span class="tool-status" :data-tone="officialStatus.tone">{{ officialStatus.label }}</span></dd></div>
            <div><dt>人工复核</dt><dd><span class="tool-status" :data-tone="reviewStatus.tone">{{ reviewStatus.label }}</span></dd></div>
          </dl>
          <div class="tool-section">
            <h3>风险提示</h3>
            <p class="hint">{{ summaryRisk }}</p>
          </div>
          <div class="tool-section">
            <h3>证据来源</h3>
            <ul v-if="lookupSources.length || evidenceLink" class="source-list">
              <li v-for="source in lookupSources" :key="source.url"><a :href="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }}</a></li>
              <li v-if="evidenceLink"><a :href="evidenceLink" target="_blank" rel="noopener noreferrer">人工复核依据</a></li>
            </ul>
            <p v-else class="hint">未提供可打开的证据链接。</p>
          </div>
        </section>
    </div>
    <section v-if="session.user" class="panel tool-panel" aria-label="证书档案">
      <div class="tool-head">
        <div>
          <h2>{{ taskId ? '项目证书档案' : '我的证书档案' }}</h2>
          <p class="hint">最近 50 次查询及 50 次人工复核。到期提醒按证面日期计算，官方状态以登记记录为准。</p>
        </div>
        <button class="action-button" type="button" :disabled="historyLoading" @click="loadHistory">刷新档案</button>
      </div>
      <p v-if="historyLoading" role="status">正在读取证书档案…</p>
      <p v-else-if="historyError" role="alert" class="error">证书档案暂时无法读取，可刷新重试。</p>
      <template v-else-if="history">
        <p v-if="!history.reviews.length && !history.lookups.length" class="hint">查询或保存复核后，可在此回看记录。</p>
        <details v-if="history.reviews.length" class="archive" open>
          <summary>人工复核 · {{ history.reviews.length }}</summary>
          <details v-for="item in history.reviews" :key="item.id" class="archive-record">
            <summary>
              {{ item.certificate.number || item.certificate.holder }} · {{ manualLabels[item.outcome] }} · {{ formatTime(item.created_at) }}
              <span v-if="certificateExpiry(item.certificate.expires_on)" class="tool-status" data-tone="warning">
                {{ certificateExpiry(item.certificate.expires_on) }}
              </span>
            </summary>
            <dl class="details-list">
              <div v-for="field in displayFields(item.certificate)" :key="field.key"><dt>{{ fieldLabels[field.key] }}</dt><dd>{{ field.display }}</dd></div>
            </dl>
            <p v-if="item.note" class="history-note">{{ item.note }}</p>
            <a v-if="httpsEvidence(item.source_url)" :href="httpsEvidence(item.source_url)" target="_blank" rel="noopener noreferrer">复核依据</a>
            <p class="hint">复核记录 {{ item.id }}{{ item.lookup_id ? ' · 查询记录 ' + item.lookup_id : '' }}</p>
          </details>
        </details>
        <details v-if="history.lookups.length" class="archive">
          <summary>查询历史 · {{ history.lookups.length }}</summary>
          <details v-for="item in history.lookups" :key="item.id" class="archive-record">
            <summary>{{ item.number }} · {{ lookupLabel(item) }} · {{ formatTime(item.checked_at) }}</summary>
            <p>{{ item.summary }}</p>
            <p class="hint">查询记录 {{ item.id }}</p>
            <ul class="source-list">
              <li v-for="source in sourcesFor(item)" :key="source.url"><a :href="source.url" target="_blank" rel="noopener noreferrer">{{ source.title }}</a></li>
            </ul>
          </details>
        </details>
      </template>
    </section>
  </section>
</template>

<script setup lang="ts">
import PageHeader from '@/components/common/PageHeader.vue'
import { computed, nextTick, onBeforeUnmount, reactive, ref, shallowRef, watch } from 'vue'
import { ApiError } from '@/api/client'
import { getTask } from '@/api/endpoints/tasks'
import { RouterLink } from 'vue-router'
import {
  listCertificateHistory, lookupCertificate, recognizeCertificate, saveCertificateReview, type CertificateFields, type CertificateLookup, type CertificateReview,
} from '@/api/endpoints/certificates'
import AppIcon from '@/components/common/AppIcon.vue'
import FieldDate from '@/components/common/FieldDate.vue'
import FieldSelect from '@/components/common/FieldSelect.vue'
import PhotoPicker from '@/components/common/PhotoPicker.vue'
import { usePhotoRecognition } from '@/composables/usePhotoRecognition'
import { certificateExpiry, certificateSchemes, httpsEvidence, matchLabels, officialSources, validityLabels } from '@/data/certificates'
import { useDashboardResource } from '@/composables/useDashboardResource'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ report?: unknown; project?: boolean }>()
const taskId = computed(() => typeof props.report === 'string' ? props.report.trim() : '')
const session = useSessionStore()
const { data: history, loading: historyLoading, error: historyError, load: loadHistory } = useDashboardResource(
  signal => session.user ? listCertificateHistory(taskId.value, signal) : Promise.resolve(null),
)
watch([taskId, () => session.user?.id], loadHistory, { immediate: true })
const projectTitle = ref('')
watch([taskId, () => props.project], async ([id, project], _, onCleanup) => {
  projectTitle.value = ''
  if (!project || !id) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  try {
    const { task } = await getTask(id, request.signal)
    if (!request.signal.aborted && task?.id === id) projectTitle.value = task.info.product
  } catch { /* The existing review API still validates the report context. */ }
}, { immediate: true })
const context = computed(() => taskId.value ? { task_id: taskId.value } : undefined)
const certificate = reactive<CertificateFields>({ scheme: 'other', number: '', issuer: '', holder: '', model: '', issued_on: '', expires_on: '' })
const fieldLabels: Record<keyof CertificateFields, string> = {
  scheme: '证书类型', number: '编号', issuer: '签发机构', holder: '持有人', model: '型号或范围', issued_on: '签发日期', expires_on: '截止日期',
}
const manualChecks = [
  { key: 'number', label: '证书编号', apiKey: 'number' },
  { key: 'holder', label: '持有人', apiKey: 'holder' },
  { key: 'model', label: '商品型号', apiKey: 'model_scope' },
  { key: 'scope', label: '认证范围', apiKey: 'model_scope' },
  { key: 'validity', label: '有效状态', apiKey: 'validity' },
] as const
const checkOptions = [
  { value: 'pending', label: '待核验' }, { value: 'checked', label: '已核对' },
  { value: 'different', label: '存在差异' }, { value: 'unknown', label: '无法确认' },
] as const
type CheckKey = typeof manualChecks[number]['key']
type CheckState = typeof checkOptions[number]['value']
const reviewChecks = reactive<Record<CheckKey, CheckState>>({ number: 'pending', holder: 'pending', model: 'pending', scope: 'pending', validity: 'pending' })
function setReviewCheck(key: CheckKey, value: CheckState) { reviewChecks[key] = value }
const manualLabels = { consistent: '人工核对资料一致', inconsistent: '发现不一致', inconclusive: '待进一步复核' }
const schemeOptions = (Object.keys(certificateSchemes) as CertificateFields['scheme'][])
  .map((value) => ({ value, label: certificateSchemes[value] }))
const reviewOptions = [
  { value: 'pending', label: '待进一步核验' },
  { value: 'consistent', label: '人工核对资料一致' },
  { value: 'inconsistent', label: '存在差异' },
  { value: 'inconclusive', label: '材料不足' },
] as const
const reviewOutcome = ref<typeof reviewOptions[number]['value']>('pending')
const review = reactive({ source_url: '', note: '' })
const { photo, result: recognition, busy: recognizing, error: recognitionError, run: recognize, cancel: cancelRecognition } =
  usePhotoRecognition(recognizeCertificate, '当前服务尚未接通证书识别。请手动填入证书资料。', '证书')
const originalUrl = ref('')
const thumbnail = computed(() => photo.value?.type.startsWith('image/') ? originalUrl.value : '')
watch(photo, (file, _, onCleanup) => {
  const url = file && typeof URL.createObjectURL === 'function' ? URL.createObjectURL(file) : ''
  originalUrl.value = url
  if (url) onCleanup(() => URL.revokeObjectURL(url))
})
const certificatePicker = ref<InstanceType<typeof PhotoPicker>>()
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
const savedReview = ref<{ label: string; tone: 'success' | 'danger' | 'warning' }>()
const reviewStatus = computed(() => savedReview.value ?? { label: saving.value ? '保存中' : '待提交', tone: 'neutral' })
const currentStep = ref<'recognition' | 'lookup' | 'review'>('recognition')
function showStep(step: typeof currentStep.value, focus = false) {
  currentStep.value = step
  if (focus) void nextTick(() => {
    const region = document.getElementById('certificate-' + step)
    const title = region?.querySelector<HTMLElement>('h2')
    title?.setAttribute('tabindex', '-1')
    title?.focus()
  })
}
const recognitionStatus = computed(() => {
  if (recognizing.value) return { label: '正在识别', tone: 'info' }
  if (recognitionError.value) return { label: '识别失败', tone: 'danger' }
  if (recognition.value?.demo) return { label: '演示识别结果', tone: 'warning' }
  if (recognition.value) return recognizedFields.value.length
    ? { label: '已提取，待核对', tone: 'info' } : { label: '未提取到字段', tone: 'warning' }
  return { label: '待识别', tone: 'neutral' }
})
const officialStatus = computed(() => {
  if (checking.value) return { label: '查询中', tone: 'info' }
  if (lookupError.value) return { label: '查询失败', tone: 'danger' }
  const result = lookup.value
  if (!result) return { label: '尚未查询', tone: 'neutral' }
  if (result.demo) return { label: '演示查询结果', tone: 'warning' }
  if (result.match === 'not_found') return { label: '未找到记录', tone: 'warning' }
  if (result.match === 'mismatch') return { label: '记录存在差异', tone: 'danger' }
  if (!hasRecord(result)) return { label: '需要人工确认', tone: 'warning' }
  return { label: '已获取官方记录', tone: 'success' }
})
function hasRecord(item: CertificateLookup) {
  return !item.demo && item.match === 'matched' && Boolean(item.record?.number?.trim()) && sourcesFor(item).length > 0
}
function lookupLabel(item: CertificateLookup) {
  if (item.demo) return '演示查询'
  return item.match === 'matched' && !hasRecord(item) ? matchLabels.unverified : matchLabels[item.match]
}
const steps = computed(() => [
  { key: 'recognition' as const, label: '证书识别', status: recognitionStatus.value.label },
  { key: 'lookup' as const, label: '信息核验', status: officialStatus.value.label },
  { key: 'review' as const, label: '人工复核', status: reviewStatus.value.label },
])
const evidenceLink = computed(() => httpsEvidence(review.source_url))
const summaryRisk = computed(() => {
  if (reviewOutcome.value === 'inconsistent' || Object.values(reviewChecks).includes('different')) return '人工复核记录了差异，请处理后再使用该证书。'
  if (lookup.value?.demo) return '当前查询为演示结果，请以官方记录和人工复核为准。'
  if (lookup.value?.match === 'mismatch') return '证面资料与登记记录存在差异，请核对后再使用。'
  if (lookup.value && ['expired', 'suspended', 'revoked', 'not_yet_valid'].includes(lookup.value.validity)) {
    return validityLabels[lookup.value.validity] + '，请核对证书的适用范围及当前状态。'
  }
  if (printedDate.value && !lookup.value) return printedDate.value + '。仍需核实官方记录与适用范围。'
  return lookup.value && hasRecord(lookup.value)
    ? '登记记录仅供本次核验，请继续确认商品型号、认证范围及有效状态。'
    : '尚无匹配的官方记录，请凭签发机构材料和可追溯的证据复核。'
})
watch([reviewChecks, reviewOutcome, review], () => {
  reviewRequest?.abort()
  reviewRequest = undefined
  saving.value = false
  savedReview.value = undefined
  reviewNotice.value = reviewError.value = recordText.value = ''
  showReviewText.value = false
}, { flush: 'sync' })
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
const missingFields = computed(() => (Object.keys(fieldLabels) as (keyof CertificateFields)[])
  .filter((key) => !recognizedFields.value.some((field) => field.key === key)).map((key) => fieldLabels[key]))
const registryFields = computed(() => displayFields(lookup.value?.record))
const portals = computed(() => officialSources[certificate.scheme] ?? [])
function sourcesFor(item?: CertificateLookup) {
  return (item?.sources ?? []).flatMap((source) => {
    const url = httpsEvidence(source.url)
    return url ? [{ url, title: source.title || new URL(url).hostname }] : []
  })
}
const lookupSources = computed(() => sourcesFor(lookup.value))
const printedDate = computed(() => {
  const today = new Date().toLocaleDateString('sv-SE')
  const { issued_on: issued, expires_on: expiry } = certificate
  if (issued && expiry && issued > expiry) return '证面日期顺序异常，请核对'
  if (issued && issued > today) return '按证面日期尚未生效'
  if (!expiry) return ''
  return certificateExpiry(expiry) || '证面到期日期尚未到达'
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
  if (filled) showStep('lookup', true)
  recognitionNotice.value = filled ? `已带入 ${filled} 项，请核对识别值后查询。` : '请根据识别结果手动确认资料。'
}

function cancelLookup(): void {
  lookupRequest?.abort()
  lookupRequest = undefined
  checking.value = false
}

watch([certificate, taskId, photo], () => {
  cancelLookup()
  lookup.value = undefined
  lookupError.value = ''
  reviewRequest?.abort()
  reviewRequest = undefined
  saving.value = false
  for (const { key } of manualChecks) reviewChecks[key] = 'pending'
  reviewOutcome.value = 'pending'
  review.source_url = review.note = ''
  savedReview.value = undefined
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
    lookup.value = result.match === 'matched' && (!hasRecord(result) || result.record?.number !== certificate.number)
      ? { ...result, match: 'unverified', validity: 'unknown', summary: '缺少可核对的同编号官方记录或有效来源，请人工确认。' }
      : result
    if (result.id) void loadHistory()
    savedReview.value = undefined
    reviewNotice.value = recordText.value = ''
    showReviewText.value = false
  } catch (error) {
    if (request.signal.aborted) return
    lookupError.value = error instanceof ApiError && [404, 501].includes(error.status)
      ? '当前服务尚未接通联网核验。可使用官方入口人工查询。'
      : '查询未完成。请重试或通过官方入口人工核对。'
  } finally {
    if (lookupRequest === request) checking.value = false
  }
}

async function recordReview(): Promise<void> {
  if (saving.value || checking.value) return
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
  const fieldNotes = manualChecks.filter(({ key }) => reviewChecks[key] !== 'pending')
    .map(({ key, label }) => `${label}：${checkOptions.find(({ value }) => value === reviewChecks[key])?.label}`)
  if (reviewOutcome.value === 'consistent' && (!Object.values(reviewChecks).every(state => state === 'checked')
    || lookup.value?.match === 'mismatch' || lookup.value?.demo || recognition.value?.demo)) {
    reviewError.value = '请核对全部项目。存在差异或使用演示材料时不能记录为资料一致。'
    return
  }
  const outcome = reviewOutcome.value === 'pending' ? 'inconclusive' : reviewOutcome.value
  const outcomeLabel = reviewOptions.find(({ value }) => value === reviewOutcome.value)?.label || manualLabels[outcome]
  const notes = [review.note, reviewOutcome.value === 'pending' ? '人工结论：待进一步核验' : '', fieldNotes.join('，')].filter(Boolean).join('\n')
  if (notes.length > 1000) {
    reviewError.value = '复核说明与逐项状态合计不能超过 1000 字符，请缩短说明。'
    return
  }
  const checkedFields = manualChecks.filter(({ key }) => reviewChecks[key] === 'checked' && key !== 'scope' && key !== 'model')
    .map(({ apiKey }) => apiKey)
  if (reviewChecks.model === 'checked' && reviewChecks.scope === 'checked') checkedFields.push('model_scope')
  const snapshot: CertificateReview = {
    certificate: { ...certificate }, context: context.value,
    lookup_id: lookup.value?.demo ? undefined : lookup.value?.id || undefined,
    source_url: review.source_url, note: notes, outcome, checked_fields: checkedFields,
  }
  const lines = [
    '人工证书复核记录',
    ...displayFields(snapshot.certificate).map(({ key, display }) => `${fieldLabels[key]}：${display}`),
    `人工结论：${outcomeLabel}`,
    ...fieldNotes,
    ...(snapshot.source_url ? [`依据：${snapshot.source_url}`] : []),
    ...(review.note ? [`说明：${review.note}`] : []),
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
      savedReview.value = {
        label: outcomeLabel + ' · 已保存',
        tone: outcome === 'consistent' && lookup.value && hasRecord(lookup.value) && lookup.value.validity === 'active'
          ? 'success' : outcome === 'inconsistent' ? 'danger' : 'warning',
      }
      reviewNotice.value = '人工复核已保存。'
      void loadHistory()
    } else if (!request.signal.aborted) throw new Error('Missing review ID')
  } catch (error) {
    if (request.signal.aborted) return
    if (error instanceof ApiError && error.status === 401) {
      reviewError.value = '请登录后保存。也可复制当前复核记录。'
      return
    }
    reviewNotice.value = '记录已整理，可复制留存。本次未保存到服务器。'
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

<style scoped src="./toolWorkbench.css"></style>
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
.btn:disabled { background:var(--c-disabled); color:var(--c-ink-2); border-color:var(--c-line); cursor:default; }
.error { color:var(--c-red); }
.tag { justify-self:start; padding-inline:var(--sp-2); border-radius:var(--r-control); background:var(--c-yellow-bg); color:var(--c-yellow); }
:is(input,select,textarea,summary,button,a):focus-visible { outline:none; box-shadow:var(--focus-ring); }
@media(max-width:400px) { .fields { grid-template-columns:minmax(0,1fr); } }

.certificate-page { --tool-left: 1fr; --tool-right: 1fr; }
.certificate-steps { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 8px; }
.certificate-steps button {
  display: flex; text-align: left; align-items: center; min-width: 0; gap: 10px; padding: 10px;
  border: 1px solid var(--tool-line); background: #fff; border-radius: 12px; font: inherit; color: var(--tool-ink); cursor: pointer;
}
.certificate-steps button:hover, .certificate-steps button[aria-current="step"] { background: var(--tool-selected); border-color: #9fcfe9; }
.certificate-steps button > span:last-child { min-width: 0; overflow-wrap: anywhere; }
.certificate-steps small, .certificate-steps strong { display: block; }
.certificate-steps small { font-size: .76rem; margin-top: 2px; }
.step-number { display: grid; place-items: center; width: 30px; height: 30px; flex: none; border-radius: 9px; background: var(--tool-bg); color: var(--tool-blue); font-weight: 700; }
[aria-current="step"] .step-number { background: var(--tool-blue); color: white; }
.source-preview { display: grid; place-items: center; background: var(--tool-bg); border-radius: 12px; padding: 12px; min-width: 0; }
.source-preview img { display: block; max-width: 100%; max-height: 17rem; object-fit: contain; }
.file-preview { display: grid; place-items: center; text-align: center; gap: 8px; min-width: 0; overflow-wrap: anywhere; }
.file-preview .app-icon { font-size: 25px; color: var(--tool-blue); }
.recognition-data { display: grid; gap: 10px; min-width: 0; }
.recognition-data .details-list > div, .summary-list > div, .review-check {
  display: grid; align-items: center; grid-template-columns: minmax(0,1fr) minmax(0,1.4fr);
  gap: 10px; border-bottom: 1px solid var(--tool-line); padding-block: 7px; min-width: 0;
}
.checklist { display: grid; gap: 2px; }
.checklist legend { font-weight: 700; }
.summary-list { display: grid; gap: 4px; }
.archive summary { cursor: pointer; font-weight: 650; padding-block: 10px; overflow-wrap: anywhere; }
.archive-record { border-top: 1px solid var(--tool-line); overflow-wrap: anywhere; padding-inline: 10px; }
.archive-record > summary { font-weight: 500; }
.archive-record[open] { padding-bottom: 10px; background: var(--tool-bg); }
.history-note { white-space: pre-line; }
@media (max-width: 530px) {
  .certificate-steps button { align-items: flex-start; flex-direction: column; gap: 5px; padding: 8px; }
  .certificate-steps { gap: 5px; }
}
</style>
