<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { ArrowDownToLine, ArrowLeft, ArrowRight, ArrowUpToLine, Download, Home, Loader2, Save, Trash2 } from 'lucide-vue-next'
import { getSlides, rebuildPdf } from '../lib/api'
import type { SlideItem } from '../types'

const props = defineProps<{ runId: string }>()

const slides = ref<SlideItem[]>([])
const currentIndex = ref(0)
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const message = ref('')
const pdfHref = ref(`/api/runs/${props.runId}/pdf`)
const thumbStripRef = ref<HTMLElement | null>(null)
const trashStripRef = ref<HTMLElement | null>(null)

const activeSlides = computed(() => slides.value.filter((slide) => slide.active))
const trashSlides = computed(() => slides.value.filter((slide) => !slide.active))
const current = computed(() => activeSlides.value[currentIndex.value] ?? null)
const activeIndex = computed(() => (current.value ? currentIndex.value + 1 : null))

function clampCurrent() {
  currentIndex.value = Math.max(0, Math.min(currentIndex.value, activeSlides.value.length - 1))
}

function activeLabel(slide: SlideItem) {
  return `第 ${activeSlides.value.indexOf(slide) + 1} 页`
}

function select(index: number) {
  currentIndex.value = index
  clampCurrent()
  scrollCurrentThumbIntoView()
}

function moveCurrent(target: number) {
  if (target < 0 || target >= activeSlides.value.length || target === currentIndex.value) return
  const item = current.value
  const targetItem = activeSlides.value[target]
  if (!item || !targetItem) return
  const itemIndex = slides.value.indexOf(item)
  const targetIndex = slides.value.indexOf(targetItem)
  slides.value.splice(itemIndex, 1)
  slides.value.splice(targetIndex, 0, item)
  currentIndex.value = target
}

function toggleCurrent() {
  if (!current.value) return
  removeCurrent()
}

function removeCurrent() {
  const item = current.value
  if (!item) return
  item.active = false
  clampCurrent()
  scrollCurrentThumbIntoView()
}

function restoreSlide(slide: SlideItem) {
  slide.active = true
  select(activeSlides.value.indexOf(slide))
  scrollCurrentThumbIntoView()
}

function selectSlide(slide: SlideItem) {
  const index = activeSlides.value.indexOf(slide)
  if (index >= 0) select(index)
}

function scrollThumbs(event: WheelEvent) {
  event.preventDefault()
  const distance = Math.abs(event.deltaY) > Math.abs(event.deltaX) ? event.deltaY : event.deltaX
  if (Math.abs(distance) < 1) return
  const direction = distance > 0 ? 1 : -1
  select(currentIndex.value + direction)
}

function scrollCurrentThumbIntoView() {
  nextTick(() => {
    const strip = thumbStripRef.value
    if (!strip) return
    const currentThumb = strip.querySelector<HTMLElement>('[data-current="true"]')
    currentThumb?.scrollIntoView({
      behavior: 'smooth',
      block: 'nearest',
      inline: 'center',
    })
  })
}

function scrollTrash(event: WheelEvent) {
  if (!trashStripRef.value) return
  event.preventDefault()
  const distance = Math.abs(event.deltaY) > Math.abs(event.deltaX) ? event.deltaY : event.deltaX
  trashStripRef.value.scrollBy({
    left: distance * 1.8,
    behavior: 'auto',
  })
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await getSlides(props.runId)
    const active = data.slides.filter((slide) => slide.active).sort((left, right) => (left.order || 0) - (right.order || 0))
    const removed = data.slides.filter((slide) => !slide.active)
    slides.value = active.concat(removed)
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : '加载失败'
  } finally {
    loading.value = false
  }
}

async function save() {
  saving.value = true
  error.value = ''
  message.value = ''
  try {
    const selected = activeSlides.value.map((slide) => slide.filename)
    const run = await rebuildPdf(props.runId, selected)
    if (run.pdf_url) {
      pdfHref.value = run.pdf_url
    }
    message.value = `已重新生成，保留 ${run.slide_count} 页`
  } catch (exc) {
    error.value = exc instanceof Error ? exc.message : '重新生成失败'
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <main class="min-h-screen bg-[#f7f1e8] px-4 py-5 text-slate-900 sm:px-6 lg:px-8">
    <header class="mx-auto flex max-w-7xl flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="text-3xl font-semibold tracking-normal text-slate-950">审阅课件页</h1>
        <p class="mt-1 text-sm text-slate-500">运行：{{ runId }}</p>
      </div>
      <div class="flex flex-wrap gap-2">
        <a href="/" class="inline-flex min-h-10 items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm ring-1 ring-black/5">
          <Home class="h-4 w-4" /> 返回首页
        </a>
        <a :href="pdfHref" target="_blank" class="inline-flex min-h-10 items-center gap-2 rounded-lg bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm ring-1 ring-black/5">
          <Download class="h-4 w-4" /> 打开 PDF
        </a>
        <button :disabled="saving || activeSlides.length === 0" class="inline-flex min-h-10 items-center gap-2 rounded-lg bg-mint-600 px-4 py-2 text-sm font-medium text-white shadow-sm disabled:opacity-50" @click="save">
          <Loader2 v-if="saving" class="h-4 w-4 animate-spin" />
          <Save v-else class="h-4 w-4" />
          重新生成
        </button>
      </div>
    </header>

    <section class="mx-auto mt-5 max-w-7xl">
      <div v-if="loading" class="grid min-h-[60vh] place-items-center rounded-lg bg-white/80">
        <Loader2 class="h-8 w-8 animate-spin text-mint-600" />
      </div>
      <div v-else-if="error" class="rounded-lg bg-white p-5 text-sm text-red-700 shadow-sm">{{ error }}</div>
      <div v-else-if="current" class="grid gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div class="soft-shadow relative flex min-h-[64vh] items-center justify-center overflow-hidden rounded-lg bg-slate-100 ring-1 ring-black/5">
          <img :src="current.url" :alt="current.filename" class="max-h-[78vh] w-full object-contain" />
          <button
            id="overlayPrevBtn"
            class="group absolute left-5 top-1/2 flex h-40 w-20 -translate-y-1/2 items-center justify-center rounded-full bg-slate-950/16 shadow-2xl ring-1 ring-white/20 backdrop-blur-md transition hover:bg-slate-950/34 disabled:pointer-events-none disabled:opacity-0"
            :disabled="currentIndex === 0"
            aria-label="上一页"
            @click="select(currentIndex - 1)"
          >
            <span class="nav-chevron nav-chevron-left border-l-4 border-t-4"></span>
          </button>
          <button
            id="overlayNextBtn"
            class="group absolute right-5 top-1/2 flex h-40 w-20 -translate-y-1/2 items-center justify-center rounded-full bg-slate-950/16 shadow-2xl ring-1 ring-white/20 backdrop-blur-md transition hover:bg-slate-950/34 disabled:pointer-events-none disabled:opacity-0"
            :disabled="currentIndex === activeSlides.length - 1"
            aria-label="下一页"
            @click="select(currentIndex + 1)"
          >
            <span class="nav-chevron nav-chevron-right border-l-4 border-t-4"></span>
          </button>
        </div>
        <aside class="soft-shadow grid gap-4 rounded-lg bg-white p-5 ring-1 ring-black/5">
          <div>
            <div class="text-xl font-semibold text-slate-950">第 {{ activeIndex }} 页</div>
            <div class="mt-1 text-sm text-slate-500">{{ currentIndex + 1 }} / {{ activeSlides.length }} · {{ current.filename }}</div>
          </div>
          <div class="rounded-lg bg-emerald-50 px-3 py-2 text-sm font-medium text-mint-600">
            保留在 PDF 中
          </div>
          <div class="grid grid-cols-2 gap-2">
            <button class="rounded-lg bg-slate-100 px-3 py-2 text-sm font-medium text-slate-700 disabled:opacity-40" :disabled="currentIndex === 0" @click="select(currentIndex - 1)">
              上一页
            </button>
            <button class="rounded-lg bg-slate-100 px-3 py-2 text-sm font-medium text-slate-700 disabled:opacity-40" :disabled="currentIndex === activeSlides.length - 1" @click="select(currentIndex + 1)">
              下一页
            </button>
            <button class="inline-flex items-center justify-center gap-2 rounded-lg bg-slate-100 px-3 py-2 text-sm font-medium text-slate-700 disabled:opacity-40" :disabled="currentIndex === 0" @click="moveCurrent(currentIndex - 1)">
              <ArrowLeft class="h-4 w-4" /> 前移
            </button>
            <button class="inline-flex items-center justify-center gap-2 rounded-lg bg-slate-100 px-3 py-2 text-sm font-medium text-slate-700 disabled:opacity-40" :disabled="currentIndex === activeSlides.length - 1" @click="moveCurrent(currentIndex + 1)">
              后移 <ArrowRight class="h-4 w-4" />
            </button>
            <button class="inline-flex items-center justify-center gap-2 rounded-lg bg-slate-100 px-3 py-2 text-sm font-medium text-slate-700 disabled:opacity-40" :disabled="currentIndex === 0" @click="moveCurrent(0)">
              <ArrowUpToLine class="h-4 w-4" /> 置顶
            </button>
            <button class="inline-flex items-center justify-center gap-2 rounded-lg bg-slate-100 px-3 py-2 text-sm font-medium text-slate-700 disabled:opacity-40" :disabled="currentIndex === activeSlides.length - 1" @click="moveCurrent(activeSlides.length - 1)">
              <ArrowDownToLine class="h-4 w-4" /> 置底
            </button>
            <button class="col-span-2 inline-flex items-center justify-center gap-2 rounded-lg bg-rose-soft px-3 py-3 text-sm font-medium text-red-800" @click="toggleCurrent">
              <Trash2 class="h-4 w-4" />
              删除当前页
            </button>
          </div>
          <p class="text-sm text-slate-500">{{ message || `保留 ${activeSlides.length} / ${slides.length} 页，回收站 ${trashSlides.length} 页` }}</p>
        </aside>
      </div>

      <div v-if="activeSlides.length" class="mt-4 flex items-center justify-between border-t border-black/10 pt-4">
        <h2 class="text-sm font-medium text-slate-700">保留页面</h2>
        <span class="text-sm text-slate-500">{{ activeSlides.length }} 页</span>
      </div>
      <nav
        v-if="activeSlides.length"
        ref="thumbStripRef"
        class="mt-3 flex gap-3 overflow-x-auto"
        @wheel="scrollThumbs"
      >
        <button
          v-for="slide in activeSlides"
          :key="slide.filename"
          :data-current="slide === current"
          class="grid w-36 flex-none gap-2 rounded-lg border-2 bg-white p-1 text-left shadow-sm transition"
          :class="slide === current ? 'border-mint-600' : 'border-transparent'"
          @click="selectSlide(slide)"
        >
          <img :src="slide.url" :alt="slide.filename" class="h-20 w-full rounded-md bg-slate-100 object-contain" />
          <span class="px-1 pb-1 text-xs text-slate-500">{{ activeLabel(slide) }}</span>
        </button>
      </nav>

      <div v-if="trashSlides.length" class="mt-5 flex items-center justify-between border-t border-black/10 pt-4">
        <h2 class="text-sm font-medium text-slate-700">回收站</h2>
        <span class="text-sm text-slate-500">{{ trashSlides.length }} 页，可从这里恢复</span>
      </div>
      <nav
        v-if="trashSlides.length"
        ref="trashStripRef"
        class="mt-3 flex gap-3 overflow-x-auto rounded-lg bg-white/55 p-3 ring-1 ring-black/5"
        @wheel="scrollTrash"
      >
        <button
          v-for="slide in trashSlides"
          :key="slide.filename"
          class="grid w-36 flex-none gap-2 rounded-lg border border-transparent bg-white p-1 text-left opacity-70 shadow-sm transition hover:opacity-100"
          @click="restoreSlide(slide)"
        >
          <img :src="slide.url" :alt="slide.filename" class="h-20 w-full rounded-md bg-slate-100 object-contain grayscale" />
          <span class="px-1 pb-1 text-xs text-slate-500">点击恢复</span>
        </button>
      </nav>
    </section>
  </main>
</template>

<style scoped>
.nav-chevron {
  display: block;
  width: 26px;
  height: 26px;
  border-color: rgba(255, 255, 255, 0.9);
  transform-origin: center;
  transition: border-color 150ms ease, transform 150ms ease;
}

.nav-chevron-left {
  transform: rotate(-45deg);
}

.nav-chevron-right {
  transform: rotate(135deg);
}

.group:hover .nav-chevron {
  border-color: #fff;
}

.group:hover .nav-chevron-left {
  transform: scale(1.08) rotate(-45deg);
}

.group:hover .nav-chevron-right {
  transform: scale(1.08) rotate(135deg);
}
</style>
