<template>
  <div class="rel-filters">
    <input
      class="fin rel-q"
      :value="modelValue.q"
      :placeholder="t('machines.relation.filters.q')"
      @input="onInput('q', $event)"
    />
    <label class="rel-f">
      <span>{{ t('machines.relation.filters.cluster') }}</span>
      <select class="fin" :value="modelValue.cluster" @change="onSelect('cluster', $event)">
        <option value="">{{ t('machines.relation.filters.all') }}</option>
        <option v-for="v in options.clusters" :key="v" :value="v">{{ v }}</option>
      </select>
    </label>
    <label class="rel-f">
      <span>{{ t('machines.relation.filters.state') }}</span>
      <select class="fin" :value="modelValue.state" @change="onSelect('state', $event)">
        <option value="">{{ t('machines.relation.filters.all') }}</option>
        <option v-for="v in options.states" :key="v" :value="v">{{ t(`machines.status.${v}`) }}</option>
      </select>
    </label>
    <label class="rel-f">
      <span>{{ t('machines.relation.filters.pipeline') }}</span>
      <select class="fin" :value="modelValue.pipeline" @change="onSelect('pipeline', $event)">
        <option value="">{{ t('machines.relation.filters.all') }}</option>
        <option v-for="v in options.pipelines" :key="v" :value="v">{{ v }}</option>
      </select>
    </label>
    <label class="rel-f">
      <span>{{ t('machines.relation.filters.snapshotState') }}</span>
      <select class="fin" :value="modelValue.snapshotState" @change="onSelect('snapshotState', $event)">
        <option value="">{{ t('machines.relation.filters.all') }}</option>
        <option v-for="v in SNAPSHOT_STATES" :key="v" :value="v">
          {{ t(`machines.relation.snapshotState.${v}`) }}
        </option>
      </select>
    </label>
    <button type="button" class="btn sm ghost" @click="reset">{{ t('machines.relation.filters.reset') }}</button>
  </div>
</template>

<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import {
  EMPTY_RELATION_FILTERS,
  type RelationFilterState,
  type SnapshotState
} from '@/views/machines.viewmodel'

export interface RelationFilterOptions {
  clusters: string[]
  roles: string[]
  states: string[]
  profiles: string[]
  pipelines: string[]
  models: string[]
  services: string[]
}

const props = defineProps<{ modelValue: RelationFilterState; options: RelationFilterOptions }>()
const emit = defineEmits<{ (e: 'update:modelValue', value: RelationFilterState): void }>()
const { t } = useI18n()

const SNAPSHOT_STATES: SnapshotState[] = ['online', 'stale', 'offline', 'unknown']

function patch(key: keyof RelationFilterState, value: string): void {
  emit('update:modelValue', { ...props.modelValue, [key]: value } as RelationFilterState)
}

function onInput(key: keyof RelationFilterState, event: Event): void {
  patch(key, (event.target as HTMLInputElement).value)
}

function onSelect(key: keyof RelationFilterState, event: Event): void {
  patch(key, (event.target as HTMLSelectElement).value)
}

function reset(): void {
  emit('update:modelValue', { ...EMPTY_RELATION_FILTERS })
}
</script>

<style scoped lang="less">
.rel-filters {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px 12px;
  padding: 10px 12px;
  border: 1px solid var(--s2s-color-border);
  border-radius: 6px;
  background: var(--s2s-color-surface-2);
}
.rel-q { min-width: 240px; flex: 1 1 240px; }
.rel-f { display: flex; flex-direction: column; gap: 3px; font-size: 11px; color: var(--s2s-color-muted); }
.rel-f select { min-width: 110px; max-width: 180px; }
</style>
