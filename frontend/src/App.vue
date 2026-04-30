<script setup lang="ts">
import { computed } from 'vue'
import UploadPage from './components/UploadPage.vue'
import ReviewPage from './components/ReviewPage.vue'

const path = computed(() => window.location.pathname)
const reviewRunId = computed(() => {
  const match = path.value.match(/^\/review\/([^/]+)$/)
  return match ? decodeURIComponent(match[1]) : null
})
</script>

<template>
  <ReviewPage v-if="reviewRunId" :run-id="reviewRunId" />
  <UploadPage v-else />
</template>
