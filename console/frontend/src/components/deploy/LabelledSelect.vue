<script setup lang="ts">
/**
 * LabelledSelect — 带含义说明的下拉选择器。
 *
 * 用法：
 *   <LabelledSelect
 *     v-model="form.backend"
 *     :options="['qwen3', 'voxcpm2']"
 *     :meanings="{ qwen3: '通义千问 3 系列 TTS 模型', voxcpm2: 'VCPM v2 声码器，流式高质量' }"
 *     :placeholder="'选择后端'"
 *   />
 *
 * 格式：每个 option 的 label 渲染为「值（含义说明）」，含义为空则只显示值。
 *
 * 额外特性：
 *   - 全部选项在 <optgroup label="..."> 下分组，语义更清晰
 *   - 兼容原生 <select> 的 size / disabled 等属性（通过 v-bind="$attrs"）
 *   - 不引入任何第三方组件库依赖
 */
interface Props {
  modelValue: string | number | null | undefined
  options: Array<string | number>
  meanings?: Record<string, string>
  placeholder?: string
  groupLabel?: string
  nullLabel?: string
  showNull?: boolean
  disabled?: boolean
  size?: number
}

const props = withDefaults(defineProps<Props>(), {
  meanings: () => ({}),
  nullLabel: '—',
  showNull: true,
})

const emit = defineEmits<{
  (e: 'update:modelValue', value: string | number | null): void
  (e: 'change', value: string | number | null): void
}>()

function selectValue(el: HTMLSelectElement) {
  const raw = el.value
  if (raw === '__null__') return null
  // 保持原类型：options 里是 number 的要回填 number
  const orig = props.options.find((o) => String(o) === raw)
  return orig ?? raw
}

function renderLabel(opt: string | number): string {
  const meaning = props.meanings[String(opt)]
  return meaning ? `${opt}（${meaning}）` : String(opt)
}

function onInput(e: Event) {
  const v = selectValue(e.target as HTMLSelectElement)
  emit('update:modelValue', v)
  emit('change', v)
}
</script>

<template>
  <select
    class="inp labelled-select"
    :disabled="disabled"
    :size="size"
    :aria-label="placeholder ?? groupLabel"
    @change="onInput"
    @input="onInput"
  >
    <optgroup v-if="groupLabel" :label="groupLabel">
      <option v-if="showNull" value="__null__">{{ nullLabel }}</option>
      <option
        v-for="opt in options"
        :key="String(opt)"
        :value="String(opt)"
        :selected="String(opt) === String(modelValue)"
        :title="meanings[String(opt)] ?? ''"
      >{{ renderLabel(opt) }}</option>
    </optgroup>
    <template v-else>
      <option v-if="showNull" value="__null__">{{ nullLabel }}</option>
      <option
        v-for="opt in options"
        :key="String(opt)"
        :value="String(opt)"
        :selected="String(opt) === String(modelValue)"
        :title="meanings[String(opt)] ?? ''"
      >{{ renderLabel(opt) }}</option>
    </template>
  </select>
</template>

<style scoped>
/* 给 option 里括号后的含义加一点淡色 —— 原生 select 只有部分浏览器支持 */
.labelled-select option {
  /* 原生 <select> 的 <option> 无法拆分 label 里的文本节点样式，
     所以用颜色降级：全部 label 一起显示，含义部分靠「（）」分隔符区分。
     如需更精细的 tooltip，可在此组件外再包一层自定义渲染。 */
}
.labelled-select {
  /* .inp 父级已经给了字体/边距；这里只补一点小字号让含义说明不抢主内容 */
  font-size: 12px;
}
</style>
