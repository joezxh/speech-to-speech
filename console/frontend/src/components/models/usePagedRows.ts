import { computed, ref, unref, watch, type Ref } from 'vue'

/** 三标签页列表统一分页：默认每页 10 行，数据/筛选变化后自动回到合法页。 */
export function usePagedRows<T>(rows: Ref<T[]> | (() => T[])): {
  page: Ref<number>
  pageSize: Ref<number>
  totalPages: Ref<number>
  pagedRows: Ref<T[]>
  from: Ref<number>
  to: Ref<number>
  go: (value: number) => void
} {
  const page = ref(1)
  const pageSize = ref(10)
  const source = computed(() => unref(typeof rows === 'function' ? rows() : rows))
  const totalPages = computed(() => Math.max(1, Math.ceil(source.value.length / pageSize.value)))
  const from = computed(() => (source.value.length ? (page.value - 1) * pageSize.value + 1 : 0))
  const to = computed(() => Math.min(page.value * pageSize.value, source.value.length))
  const pagedRows = computed(() => source.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value))

  watch(totalPages, (value) => {
    if (page.value > value) page.value = value
  })
  watch(source, () => {
    if (page.value > totalPages.value) page.value = totalPages.value
  })

  function go(value: number): void {
    page.value = Math.min(Math.max(1, Math.trunc(value) || 1), totalPages.value)
  }

  return { page, pageSize, totalPages, pagedRows, from, to, go }
}
