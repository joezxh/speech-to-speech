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
  /** 下拉面板展开时最多显示的行数（原生 select size 属性）；默认不展开只显示当前值。 */
  panelSize?: number
  /**
   * 标签顺序：默认 `值（含义）`；为 true 时渲染为 `含义（值）`。
   * W7 KV 探测的事件类型筛选要求「中文（英文原值）」展示，故增加此开关，
   * 对既有调用方完全向后兼容（默认 false）。
   */
  meaningFirst?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  meanings: () => ({}),
  placeholder: '',
  groupLabel: '',
  nullLabel: '—',
  showNull: true,
  size: 0,
  panelSize: 0,
  meaningFirst: false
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
  if (!meaning) return String(opt)
  return props.meaningFirst ? `${meaning}（${opt}）` : `${opt}（${meaning}）`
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
    :class="{ expanded: panelSize > 1 }"
    :disabled="disabled"
    :size="panelSize > 1 ? panelSize : undefined"
    :aria-label="placeholder || groupLabel || undefined"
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
      >
        {{ renderLabel(opt) }}
      </option>
    </optgroup>
    <template v-else>
      <option v-if="showNull" value="__null__">{{ nullLabel }}</option>
      <option
        v-for="opt in options"
        :key="String(opt)"
        :value="String(opt)"
        :selected="String(opt) === String(modelValue)"
        :title="meanings[String(opt)] ?? ''"
      >
        {{ renderLabel(opt) }}
      </option>
    </template>
  </select>
</template>

<style scoped>
/**
 * 深色主题原生 <select> 下拉 —— 四态可访问性配色（WCAG AA 4.5:1）
 *
 *   状态          背景                  文字                对比度
 *   ─────────    ─────────            ─────────           ───────
 *   默认 option   #1b2030              #e2e8f0             13:1  ✅
 *   hover (Chrome)  #2a3352            #f1f5f9             10:1  ✅
 *   :checked/:focus  #3b82f6          #ffffff              4.7:1 ✅
 *   控件本身       rgba(17, 24, 39)   #e2e8f0 + 白箭头    13:1 ✅
 *
 * Firefox / Safari 不支持原生 option 的 hover 样式，会降级为系统色 ——
 * 但默认/选中/控件本身的样式在三者上都生效，可读性仍有保障。
 */
.labelled-select {
  /* 控件本体：深色底 + 高对比文字 + 白色下拉箭头（消除浏览器默认浅白主题） */
  font-size: 12px;
  color: #e2e8f0;
  background-color: rgba(17, 24, 39, 0.85);
  background-image: url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'><path fill='%23cbd5e1' d='M6 8L0 0h12z'/></svg>");
  background-repeat: no-repeat;
  background-position: right 8px center;
  background-size: 10px 6px;
  padding: 5px 26px 5px 8px;
  min-height: 28px;
  border: 1px solid rgba(148, 163, 184, 0.25);
  border-radius: 4px;
  cursor: pointer;
  line-height: 1.3;

  /* 多行展开态：隐藏下拉箭头，变成长列表 */
  &.expanded {
    background-image: none;
    height: auto;
    padding: 4px 8px;
    max-height: none;
    overflow-y: auto;
  }

  /* 激活（点击）态：轻微亮边 */
  &:focus {
    outline: none;
    border-color: rgba(59, 130, 246, 0.8);
    box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.25);
  }
  &:disabled {
    opacity: 0.55;
    cursor: not-allowed;
  }
}

/* option 列表：必须放在非 scoped 或 :deep 之外 —— 但原生 <select> 的 option
   在 scoped 里同样能命中（不像 Portal 组件），所以这里继续用 scoped 即可。 */
.labelled-select option {
  /* Chrome / Edge 默认选项文字 + 深色面板背景 */
  background-color: #1b2030;
  color: #e2e8f0;
  padding: 5px 8px;
  font-size: 12px;
}
.labelled-select option:hover {
  /* Chrome 独有 hover 态：hover panel 上的鼠标高亮 */
  background-color: #2a3352 !important;
  color: #f1f5f9 !important;
}
.labelled-select option:checked {
  /* 当前下拉列表顶部被选中显示的值（控件自身） + 面板里选中项高亮 */
  background-color: #3b82f6 !important;
  color: #ffffff !important;
}

.labelled-select optgroup {
  font-weight: 600;
  color: #94a3b8;
  background-color: #1b2030;
  font-size: 11px;
  letter-spacing: 0.3px;
  padding: 4px 8px 2px;
}
.labelled-select optgroup option {
  font-weight: normal;
  font-size: 12px;
  color: #e2e8f0;
}
</style>
