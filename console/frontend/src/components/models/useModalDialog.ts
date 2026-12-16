import { nextTick, ref, watch, type Ref } from 'vue'

/**
 * 用 showModal() 打开 <dialog>，让弹窗进入 top layer 并在屏幕居中。
 * 直接用 :open 只会切换属性，dialog 仍留在原文档流（表现为列表底部）。
 * jsdom 等环境未提供 showModal 时回退到 open 属性，测试仍可查询内容。
 */
export function useModalDialog<T>(state: Ref<T>): Ref<HTMLDialogElement | null> {
  const dialog = ref<HTMLDialogElement | null>(null)
  watch(state, async () => {
    await nextTick()
    const el = dialog.value
    if (!el) return
    const shouldOpen = Boolean(state.value)
    if (shouldOpen && !el.open) {
      if (typeof el.showModal === 'function') el.showModal()
      else el.setAttribute('open', '')
    } else if (!shouldOpen && el.open) {
      if (typeof el.close === 'function') el.close()
      else el.removeAttribute('open')
    }
  })
  return dialog
}
