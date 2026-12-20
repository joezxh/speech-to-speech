/** 只有对话舞台把内容区当固定画板；其余 voice-face 页交给外壳内容区自己滚动。 */
export function shellContentClass(
  routeName: string | symbol | null | undefined
): Record<'shell__content--stage', boolean> {
  return { 'shell__content--stage': routeName === 'voice' }
}

/** 标签栏和右键菜单共用的循环键盘索引。无效按键返回 null，调用方保留浏览器默认行为。 */
export function nextRovingIndex(currentIndex: number, itemCount: number, key: string): number | null {
  if (itemCount <= 0) return null

  switch (key) {
    case 'ArrowRight':
    case 'ArrowDown':
      return (Math.max(currentIndex, -1) + 1) % itemCount
    case 'ArrowLeft':
    case 'ArrowUp':
      return (Math.min(Math.max(currentIndex, 0), itemCount - 1) - 1 + itemCount) % itemCount
    case 'Home':
      return 0
    case 'End':
      return itemCount - 1
    default:
      return null
  }
}

export interface ContextMenuAnchor {
  left: number
  bottom: number
}

export interface ViewportSize {
  width: number
  height: number
}

const CONTEXT_MENU_WIDTH = 240
const CONTEXT_MENU_HEIGHT = 170
const CONTEXT_MENU_GAP = 8

/** 让键盘触发的菜单从标签下方展开，同时在小视口内保留 8px 安全边距。 */
export function contextMenuPosition(
  anchor: ContextMenuAnchor,
  viewport: ViewportSize
): { x: number; y: number } {
  return {
    x: Math.min(
      Math.max(CONTEXT_MENU_GAP, anchor.left),
      Math.max(CONTEXT_MENU_GAP, viewport.width - CONTEXT_MENU_WIDTH - CONTEXT_MENU_GAP)
    ),
    y: Math.min(
      Math.max(CONTEXT_MENU_GAP, anchor.bottom + 4),
      Math.max(CONTEXT_MENU_GAP, viewport.height - CONTEXT_MENU_HEIGHT - CONTEXT_MENU_GAP)
    )
  }
}
