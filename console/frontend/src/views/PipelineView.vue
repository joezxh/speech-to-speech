<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'

const route = useRoute()
const { t } = useI18n()

const profile = computed(() => (route.query.profile as string) || 'prod')
</script>

<template>
  <div class="pipeline-view">
    <header class="pipeline-view__bar">
      <h2 class="pipeline-view__title">{{ t('pipeline.title') }}</h2>
      <span class="pipeline-view__profile">{{ profile }}</span>
    </header>
    <div class="pipeline-view__body">
      <section class="pipeline-view__canvas">
        <div class="pipeline-view__placeholder">{{ t('pipeline.tabs.topology') }}</div>
      </section>
      <aside class="pipeline-view__inspector">
        <div class="pipeline-view__placeholder">{{ t('pipeline.inspector.empty') }}</div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.pipeline-view {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.pipeline-view__bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  border-bottom: 1px solid var(--border-color, #eee);
}
.pipeline-view__title {
  margin: 0;
  font-size: 16px;
}
.pipeline-view__body {
  display: flex;
  flex: 1;
  min-height: 0;
}
.pipeline-view__canvas {
  flex: 1;
}
.pipeline-view__inspector {
  width: 320px;
  border-left: 1px solid var(--border-color, #eee);
}
.pipeline-view__placeholder {
  padding: 16px;
  color: #888;
}
</style>
