<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { ChevronDown, Download, FileVideo, Heart, Loader2, Settings2, Sparkles } from 'lucide-vue-next'
import { createRun, getRun } from '../lib/api'
import type { RunRecord } from '../types'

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

const file = ref<File | null>(null)
const presetKey = ref<PresetKey>('balanced')
const showAdvanced = ref(false)
const roi = ref('20,90,950,540')
const frameInterval = ref('1')
const minClusterSeconds = ref('0')
const changeConfirmations = ref('1')
const ocr = ref('auto')
const ocrSplit = ref('false')
const ocrSampleInterval = ref('10')
const dedupeImageThreshold = ref('350')
const similarityThreshold = ref('250')
const visualDuplicateThreshold = ref('260')
const annotationDuplicateThreshold = ref('430')
const minSharpness = ref('800')
const currentRun = ref<RunRecord | null>(null)
const error = ref('')
const isSubmitting = ref(false)
let pollTimer: number | null = null

const selectedPreset = computed(() => presets.find((preset) => preset.key === presetKey.value) ?? presets[0])
const completed = computed(() => currentRun.value?.status === 'completed')
const running = computed(() => currentRun.value?.status === 'queued' || currentRun.value?.status === 'running')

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
  file.value = input.files?.[0] ?? null
}

function formValue(formData: FormData, name: string, value: string) {
  formData.append(name, value)
}

async function submit() {
  if (!file.value || isSubmitting.value) return
  isSubmitting.value = true
  error.value = ''
  currentRun.value = null
  const formData = new FormData()
  formData.append('video', file.value)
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
  formValue(formData, 'debug', 'true')
  try {
    const run = await createRun(formData)
    currentRun.value = run
    startPolling(run.run_id)
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : '启动失败'
    isSubmitting.value = false
  }
}

function startPolling(runId: string) {
  stopPolling()
  pollTimer = window.setInterval(async () => {
    try {
      const run = await getRun(runId)
      currentRun.value = run
      if (run.status === 'completed' || run.status === 'failed') {
        stopPolling()
        isSubmitting.value = false
      }
    } catch (exc) {
      error.value = exc instanceof Error ? exc.message : '状态刷新失败'
      stopPolling()
      isSubmitting.value = false
    }
  }, 1800)
}

function stopPolling() {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
}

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
        <form class="grid gap-5" @submit.prevent="submit">
          <label class="group grid cursor-pointer gap-3 rounded-lg border border-dashed border-emerald-300 bg-emerald-50/60 p-5 text-center transition hover:bg-emerald-50">
            <input class="sr-only" type="file" accept="video/*" required @change="chooseFile" />
            <span class="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-white text-mint-600 shadow-sm">
              <FileVideo class="h-7 w-7" />
            </span>
            <span class="text-base font-medium text-slate-950">{{ file ? file.name : '选择课程视频' }}</span>
            <span class="text-sm text-slate-500">支持常见视频格式</span>
          </label>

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
            <label class="grid gap-1 text-sm text-slate-600">OCR 间隔秒 <input v-model="ocrSampleInterval" type="number" step="1" min="0" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">去重图像阈值 <input v-model="dedupeImageThreshold" type="number" step="1" min="0" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">最短页秒数 <input v-model="minClusterSeconds" type="number" step="0.5" min="0" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
            <label class="grid gap-1 text-sm text-slate-600">换页确认数 <input v-model="changeConfirmations" type="number" step="1" min="1" class="rounded-md border border-slate-200 bg-white px-3 py-2 text-slate-950" /></label>
          </div>

          <button
            type="submit"
            :disabled="!file || isSubmitting"
            class="inline-flex min-h-12 items-center justify-center gap-2 rounded-lg bg-mint-600 px-5 py-3 font-medium text-white shadow-sm transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Loader2 v-if="isSubmitting" class="h-5 w-5 animate-spin" />
            开始整理
          </button>
        </form>

        <section v-if="currentRun || error" class="mt-5 rounded-lg bg-slate-50 p-4 ring-1 ring-slate-200">
          <div class="flex items-center justify-between gap-3">
            <div>
              <div class="text-sm font-medium text-slate-950">{{ error ? '处理失败' : completed ? '整理完成' : running ? '正在整理' : '任务状态' }}</div>
              <div class="mt-1 text-sm text-slate-500">{{ error || currentRun?.run_id }}</div>
            </div>
            <Loader2 v-if="running" class="h-5 w-5 animate-spin text-mint-600" />
          </div>
          <div v-if="completed && currentRun" class="mt-4 flex flex-wrap gap-3">
            <a :href="currentRun.review_url || '#'" class="rounded-lg bg-mint-600 px-4 py-2 text-sm font-medium text-white">审阅页面</a>
            <a :href="currentRun.pdf_url || '#'" target="_blank" class="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-medium text-slate-700 ring-1 ring-slate-200">
              <Download class="h-4 w-4" /> 下载 PDF
            </a>
            <span class="py-2 text-sm text-slate-500">共 {{ currentRun.slide_count }} 页</span>
          </div>
        </section>
      </div>
    </section>
  </main>
</template>
