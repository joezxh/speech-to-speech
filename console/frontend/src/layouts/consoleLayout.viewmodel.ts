/** 只有对话舞台把内容区当固定画板；其余 voice-face 页交给外壳内容区自己滚动。 */
export function shellContentClass(
  routeName: string | symbol | null | undefined
): Record<'shell__content--stage', boolean> {
  return { 'shell__content--stage': routeName === 'voice' }
}
