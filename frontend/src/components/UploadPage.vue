<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ChevronDown, Download, FileVideo, Heart, Loader2, Settings2, Sparkles } from 'lucide-vue-next'
import { createBatch, getBatch } from '../lib/api'
import type { BatchRecord, RunRecord } from '../types'

type PresetKey = 'safe' | 'balanced' | 'compact'

interface Preset {
  key: PresetKey
  label: string
  hint: string
  values: {
    similarity_threshold: string
    visual_duplicate_threshold: string
    annotation_duplicate_threshold: string
    min_sharpness: string
  }
}

interface BatchHistoryItem {
  batch_id: string
  label: string
  created_at: string
}

const presets: Preset[] = [
  {
    key: 'balanced',
    label: '均衡整理',
    hint: '推荐',
    values: {
      similarity_threshold: '250',
      visual_duplicate_threshold: '260',
      annotation_duplicate_threshold: '430',
      min_sharpness: '800',
    },
  },
  {
    key: 'safe',
    label: '稳妥保页',
    hint: '少漏页',
    values: {
      similarity_threshold: '230',
      visual_duplicate_threshold: '220',
      annotation_duplicate_threshold: '390',
      min_sharpness: '760',
    },
  },
  {
    key: 'compact',
    label: '精简去重',
    hint: '少重复',
    values: {
      similarity_threshold: '270',
      visual_duplicate_threshold: '310',
      annotation_duplicate_threshold: '480',
      min_sharpness: '850',
    },
  },
]

const selectedFiles = ref<File[]>([])
const LAST_BATCH_KEY = 'video-slide-extractor:last-batch-id'
const BATCH_HISTORY_KEY = 'video-slide-extractor:batch-history'
const TAB_BATCH_KEY = 'video-slide-extractor:tab-batch-id'
const presetKey = ref<PresetKey>('balanced')
const showAdvanced = ref(false)
const roi = ref('20,90,950,540')
const frameInterval = ref('1')
const minClusterSeconds = ref('0')
const changeConfirmations = ref('1')
const ocr = ref('auto')
const ocrSplit = ref('false')
const handwritingCleanup = ref('true')
const ocrSampleInterval = ref('10')
const dedupeImageThreshold = ref('350')
const similarityThreshold = ref('250')
const visualDuplicateThreshold = ref('260')
const annotationDuplicateThreshold = ref('430')
const minSharpness = ref('800')
const batchRun = ref<BatchRecord | null>(null)
const batchHistory = ref<BatchHistoryItem[]>([])
const error = ref('')
const isUploading = ref(false)
let pollTimer: number | null = null

const selectedPreset = computed(() => presets.find((preset) => preset.key === presetKey.value) ?? presets[0])
const batchDone = computed(() => {
  const batch = batchRun.value
  return !!batch && batch.total > 0 && batch.completed + batch.failed >= batch.total
})
const running = computed(() => !!batchRun.value && !batchDone.value)
const batchProgress = computed(() => {
  const batch = batchRun.value
  if (!batch || batch.total === 0) return 0
  return Math.round(((batch.completed + batch.failed) / batch.total) * 100)
})

function applyPreset(key: PresetKey) {
  presetKey.value = key
  const values = selectedPreset.value.values
  similarityThreshold.value = values.similarity_threshold
  visualDuplicateThreshold.value = values.visual_duplicate_threshold
  annotationDuplicateThreshold.value = values.annotation_duplicate_threshold
  minSharpness.value = values.min_sharpness
}

function chooseFile(event: Event) {
  const input = event.target as HTMLInputElement
  selectedFiles.value = Array.from(input.files ?? [])
}

function formValue(formData: FormData, name: string, value: string) {
  formData.append(name, value)
}

async function submit() {
  if (!selectedFiles.value.length || isUploading.value) return
  isUploading.value = true
  error.value = ''
  const formData = new FormData()
  for (const video of selectedFiles.value) {
    formData.append('videos', video)
  }
  formValue(formData, 'roi', roi.value)
  formValue(formData, 'frame_interval', frameInterval.value)
  formValue(formData, 'similarity_threshold', similarityThreshold.value)
  formValue(formData, 'min_cluster_seconds', minClusterSeconds.value)
  formValue(formData, 'change_confirmations', changeConfirmations.value)
  formValue(formData, 'ocr', ocr.value)
  formValue(formData, 'ocr_sample_interval', ocrSampleInterval.value)
  formValue(formData, 'dedupe_image_threshold', dedupeImageThreshold.value)
  formValue(formData, 'visual_duplicate_threshold', visualDuplicateThreshold.value)
  formValue(formData, 'annotation_duplicate_threshold', annotationDuplicateThreshold.value)
  formValue(formData, 'min_sharpness', minSharpness.value)
  formValue(formData, 'ocr_split', ocrSplit.value)
  formValue(formData, 'handwriting_cleanup', handwritingCleanup.value)
  formValue(formData, 'debug', 'true')
  try {
    const batch = await createBatch(formData)
    batchRun.value = batch
    rememberBatch(batch.batch_id)
    startPolling(batch.batch_id)
    selectedFiles.value = []
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : '启动失败'
  } finally {
    isUploading.value = false
  }
}

function rememberBatch(batchId: string) {
  window.localStorage.setItem(LAST_BATCH_KEY, batchId)
  window.sessionStorage.setItem(TAB_BATCH_KEY, batchId)
  const existing = batchHistory.value.filter((item) => item.batch_id !== batchId)
  const label = batchRun.value?.batch_id === batchId ? batchLabel(batchRun.value) : batchId
  batchHistory.value = [{ batch_id: batchId, label, created_at: new Date().toLocaleString() }, ...existing].slice(0, 20)
  saveBatchHistory()
  const url = new URL(window.location.href)
  url.searchParams.set('batch', batchId)
  window.history.replaceState({}, '', url)
}

async function restoreBatch() {
  loadBatchHistory()
  const batchId = new URLSearchParams(window.location.search).get('batch') || window.sessionStorage.getItem(TAB_BATCH_KEY) || window.localStorage.getItem(LAST_BATCH_KEY)
  if (!batchId || batchRun.value) return
  await selectBatch(batchId)
}

async function selectBatch(batchId: string) {
  error.value = ''
  try {
    const batch = await getBatch(batchId)
    batchRun.value = batch
    rememberBatch(batch.batch_id)
    if (batch.completed + batch.failed < batch.total) {
      startPolling(batch.batch_id)
    } else {
      stopPolling()
    }
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : '批次状态加载失败'
    batchHistory.value = batchHistory.value.filter((item) => item.batch_id !== batchId)
    saveBatchHistory()
    if (window.localStorage.getItem(LAST_BATCH_KEY) === batchId) {
      window.localStorage.removeItem(LAST_BATCH_KEY)
    }
  }
}

function startNewBatch() {
  stopPolling()
  batchRun.value = null
  error.value = ''
  window.sessionStorage.removeItem(TAB_BATCH_KEY)
  const url = new URL(window.location.href)
  url.searchParams.delete('batch')
  window.history.replaceState({}, '', url)
}

function batchLabel(batch: BatchRecord) {
  if (batch.runs.length === 1) return batch.runs[0].filename
  const first = batch.runs[0]?.filename ?? batch.batch_id
  return `${first} 等 ${batch.total} 个视频`
}

function loadBatchHistory() {
  try {
    const data = JSON.parse(window.localStorage.getItem(BATCH_HISTORY_KEY) || '[]')
    batchHistory.value = Array.isArray(data)
      ? data.filter((item): item is BatchHistoryItem => typeof item?.batch_id === 'string' && typeof item?.label === 'string' && typeof item?.created_at === 'string')
      : []
  } catch {
    batchHistory.value = []
  }
}

function saveBatchHistory() {
  window.localStorage.setItem(BATCH_HISTORY_KEY, JSON.stringify(batchHistory.value))
}

function startPolling(batchId: string) {
  stopPolling()
  pollTimer = window.setInterval(async () => {
    try {
      const batch = await getBatch(batchId)
      batchRun.value = batch
      if (batch.completed + batch.failed >= batch.total) {
        stopPolling()
      }
    } catch (exc) {
      error.value = exc instanceof Error ? exc.message : '状态刷新失败'
      stopPolling()
    }
  }, 1800)
}

function runStatusText(run: RunRecord) {
  if (run.status === 'completed') return '待审阅'
  if (run.status === 'running') return '处理中'
  if (run.status === 'queued') return '排队中'
  return '失败'
}

function stopPolling() {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
}

onMounted(restoreBatch)
onBeforeUnmount(stopPolling)
</script>

<template>
  <main class="paper-texture min-h-screen px-4 py-6 text-slate-900 sm:px-6 lg:px-8">
    <section class="mx-auto grid max-w-5xl gap-8">
      <div class="mx-auto text-center pt-8 lg:pt-12">
        <div class="inline-flex items-center gap-2 rounded-full bg-white/80 px-3 py-2 text-sm text-mint-600 shadow-sm ring-1 ring-black/5">
          <Heart class="h-4 w-4" />
          课后资料整理
        </div>
        <h1 class="mx-auto mt-6 max-w-3xl text-4xl font-semibold tracking-normal text-slate-950 sm:text-5xl">
          课件整理助手
        </h1>
        <p class="mx-auto mt-5 max-w-2xl text-lg leading-8 text-slate-600">
          把课程视频里的课件页整理成清晰 PDF，方便打印、复习和归档。
        </p>
        <div class="mx-auto mt-8 grid max-w-4xl gap-3 sm:grid-cols-3">
          <div class="rounded-lg bg-white/75 p-4 ring-1 ring-black/5">
            <div class="text-sm font-medium text-slate-950">自动抽页</div>
            <div class="mt-1 text-sm text-slate-500">识别课件变化</div>
          </div>
          <div class="rounded-lg bg-white/75 p-4 ring-1 ring-black/5">
            <div class="text-sm font-medium text-slate-950">避开手写</div>
            <div class="mt-1 text-sm text-slate-500">优先干净画面</div>
          </div>
          <div class="rounded-lg bg-white/75 p-4 ring-1 ring-black/5">
            <div class="text-sm font-medium text-slate-950">可审阅</div>
            <div class="mt-1 text-sm text-slate-500">导出前再确认</div>
          </div>
        </div>
      </div>

      <div class="soft-shadow rounded-lg bg-white/90 p-5 ring-1 ring-black/5 backdrop-blur sm:p-6 lg:p-8">
        <section class="mb-5 grid gap-3 rounded-lg bg-slate-50 p-4 ring-1 ring-slate-200">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div class="text-base font-semibold text-slate-950">批次工作台</div>
              <div class="mt-1 text-sm text-slate-500">{{ batchRun ? `当前批次 ${batchRun.batch_id}，点哪框哪个` : '可以新建批次，也可以切回最近处理过的批次' }}</div>
            </div>
            <button
              type="button"
              class="rounded-lg bg-white px-4 py-2 text-sm font-medium text-slate-700 ring-1 ring-slate-200"
              @click="startNewBatch"
            >
              新建批次
            </button>
          </div>
          <div v-if="batchHistory.length" class="flex gap-2 overflow-x-auto pb-1">
            <button
              v-for="item in batchHistory"
              :key="item.batch_id"
              type="button"
              class="grid min-w-56 flex-none gap-1 rounded-lg border px-3 py-2 text-left text-sm transition"
              :class="batchRun?.batch_id === item.batch_id ? 'border-mint-600 bg-emerald-50 text-slate-950 ring-2 ring-mint-600 ring-offset-2' : 'border-slate-200 bg-white text-slate-700 hover:border-emerald-300'"
              @click="selectBatch(item.batch_id)"
            >
              <span class="truncate font-medium">{{ item.label }}</span>
              <span class="truncate text-xs text-slate-500">{{ item.created_at }}</span>
            </button>
          </div>
        </section>

        <form class="grid gap-5" @submit.prevent="submit">
          <label class="group grid cursor-pointer gap-3 rounded-lg border border-dashed border-emerald-300 bg-emerald-50/60 p-5 text-center transition hover:bg-emerald-50">
            <input class="sr-only" type="file" accept="video/*" multiple required @change="chooseFile" />
            <span class="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-white text-mint-600 shadow-sm">
              <FileVideo class="h-7 w-7" />
            </span>
            <span class="text-base font-medium text-slate-950">
              {{ selectedFiles.length ? `已选择 ${selectedFiles.length} 个视频` : '选择课程视频' }}
            </span>
            <span class="text-sm text-slate-500">支持多选，后台会自动排队并有限并行处理</span>
          </label>

          <div v-if="selectedFiles.length" class="grid gap-2 rounded-lg bg-slate-50 p-3 text-sm text-slate-600">
            <div
              v-for="video in selectedFiles"
              :key="`${video.name}-${video.size}-${video.lastModified}`"
              class="flex items-center justify-between gap-3 rounded-md bg-white px-3 py-2 ring-1 ring-slate-200"
            >
              <span class="truncate text-slate-800">{{ video.name }}</span>
              <span class="shrink-0 text-slate-400">{{ (video.size / 1024 / 1024).toFixed(1) }} MB</span>
            </div>
          </div>

          <div>
            <div class="mb-2 flex items-center gap-2 text-sm font-medium text-slate-700">
              <Sparkles class="h-4 w-4 text-mint-600" />
              整理模式
            </div>
            <div class="grid gap-3 sm:grid-cols-3">
              <button
                v-for="preset in presets"
                :key="preset.key"
                type="button"
                class="rounded-lg border p-4 text-left transition"
                :class="presetKey === preset.key ? 'border-mint-600 bg-emerald-50 text-slate-950' : 'border-slate-200 bg-white text-slate-700 hover:border-emerald-300'"
                @click="applyPreset(preset.key)"
              >
                <div class="font-medium">{{ preset.label }}</div>
                <div class="mt-1 text-sm text-slate-500">{{ preset.hint }}</div>
              </button>
            </div>
          </div>

          <button
            type="button"
            class="flex items-center justify-between rounded-lg bg-slate-50 px-4 py-3 text-left text-sm font-medium text-slate-700 ring-1 ring-slate-200"
            @click="showAdvanced = !showAdvanced"
          >
            <span class="inline-flex items-center gap-2"><Settings2 class="h-4 w-4" /> 高级设置</span>
            <ChevronDown class="h-4 w-4 transition" :class="{ 'rotate-180': showAdvanced }" />
          </button>

          <div v-if="showAdvanced" class="grid gap-3 rounded-lg bg-slate-50 p-4 sm:grid-cols-2">
            <label class="grid gap-1 text-sm text-slate-600">课件区域 ROI <input v-model="roi" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">抽帧间隔秒 <input v-model="frameInterval" type="number" step="0.5" min="0.5" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">换页阈值 <input v-model="similarityThreshold" type="number" step="1" min="0" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">视觉重复阈值 <input v-model="visualDuplicateThreshold" type="number" step="1" min="0" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">标注重复阈值 <input v-model="annotationDuplicateThreshold" type="number" step="1" min="0" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">清晰度阈值 <input v-model="minSharpness" type="number" step="1" min="0" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">OCR <select v-model="ocr" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950"><option value="auto">自动</option><option value="require">必须启用</option><option value="off">关闭</option></select></label>
            <label class="grid gap-1 text-sm text-slate-600">OCR 补拆页 <select v-model="ocrSplit" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950"><option value="false">关闭</option><option value="true">开启</option></select></label>
            <label class="grid gap-1 text-sm text-slate-600">手写清理 <select v-model="handwritingCleanup" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950"><option value="true">开启</option><option value="false">关闭</option></select></label>
            <label class="grid gap-1 text-sm text-slate-600">OCR 间隔秒 <input v-model="ocrSampleInterval" type="number" step="1" min="0" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">去重图像阈值 <input v-model="dedupeImageThreshold" type="number" step="1" min="0" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">最短页秒数 <input v-model="minClusterSeconds" type="number" step="0.5" min="0" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">换页确认数 <input v-model="changeConfirmations" type="number" step="1" min="1" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
          </div>

          <button
            type="submit"
            :disabled="!selectedFiles.length || isUploading"
            class="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-mint-600 px-5 py-3 font-medium text-white shadow-sm transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Loader2 v-if="isUploading" class="h-5 w-5 animate-spin" />
            开始批量整理
          </button>
        </form>

        <section v-if="batchRun || error" class="mt-5 rounded-lg bg-slate-50 p-4 ring-1 ring-slate-200">
          <div class="flex items-center justify-between gap-3">
            <div>
              <div class="text-sm font-medium text-slate-950">{{ error ? '处理失败' : batchDone ? '批量整理完成' : running ? '处理进度' : '任务状态' }}</div>
              <div class="mt-1 text-sm text-slate-500">{{ error || batchRun?.batch_id }}</div>
            </div>
            <Loader2 v-if="running" class="h-5 w-5 animate-spin text-mint-600" />
          </div>

          <div v-if="batchRun" class="mt-4 grid gap-3">
            <div class="h-3 overflow-hidden rounded-full bg-white ring-1 ring-slate-200">
              <div class="h-full rounded-full bg-mint-600 transition-all" :style="{ width: `${batchProgress}%` }"></div>
            </div>
            <div class="grid gap-2 text-sm text-slate-600 sm:grid-cols-5">
              <span>总数 {{ batchRun.total }}</span>
              <span>已完成 {{ batchRun.completed }}</span>
              <span>处理中 {{ batchRun.running }}</span>
              <span>排队 {{ batchRun.queued }}</span>
              <span>失败 {{ batchRun.failed }}</span>
            </div>

            <div class="grid gap-2">
              <div
                v-for="run in batchRun.runs"
                :key="run.run_id"
                class="grid gap-3 rounded-lg bg-white p-3 ring-1 ring-slate-200 sm:grid-cols-[minmax(0,1fr)_auto]"
              >
                <div class="min-w-0">
                  <div class="truncate text-sm font-medium text-slate-950">{{ run.filename }}</div>
                  <div class="mt-1 truncate text-xs text-slate-500">{{ run.run_id }}</div>
                </div>
                <div class="flex flex-wrap items-center gap-2">
                  <span
                    class="rounded-full px-2.5 py-1 text-xs font-medium"
                    :class="run.status === 'completed' ? 'bg-emerald-50 text-mint-600' : run.status === 'failed' ? 'bg-red-50 text-red-700' : 'bg-slate-100 text-slate-600'"
                  >
                    {{ runStatusText(run) }}
                  </span>
                  <a
                    v-if="run.review_url"
                    :href="run.review_url"
                    class="rounded-lg bg-mint-600 px-3 py-2 text-sm font-medium text-white"
                  >
                    审阅页面
                  </a>
                  <a
                    v-if="run.pdf_url"
                    :href="run.pdf_url"
                    target="_blank"
                    class="inline-flex items-center gap-1 rounded-lg bg-slate-50 px-3 py-2 text-sm font-medium text-slate-700 ring-1 ring-slate-200"
                  >
                    <Download class="h-4 w-4" /> PDF
                  </a>
                  <span v-if="run.slide_count !== null" class="text-sm text-slate-500">{{ run.slide_count }} 页</span>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>
    </section>
  </main>
</template>
