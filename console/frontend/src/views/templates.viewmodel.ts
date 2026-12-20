/**
 * 模板管理聚合页（参数模板 + 管线模板双 Tab）的纯函数：
 * 负责路由 query.tab 与 Tab key 的双向映射，保证刷新/分享链接/旧入口跳转都能定位 Tab。
 */

export type TemplateHubTab = 'param' | 'pipeline'

export const TEMPLATE_HUB_TABS: readonly TemplateHubTab[] = ['param', 'pipeline']

/** 兼容旧链接 /templates?tab=templates（旧模板 Tab 的 key）。 */
const TAB_ALIAS: Record<string, TemplateHubTab> = {
  templates: 'pipeline'
}

export function resolveTemplateHubTab(raw: unknown): TemplateHubTab {
  const value = Array.isArray(raw) ? raw[0] : raw
  if (value === 'pipeline') return 'pipeline'
  if (typeof value === 'string' && TAB_ALIAS[value]) return TAB_ALIAS[value]
  return 'param'
}

/** 生成 router.replace 用的 query：默认 Tab 不带参数，保持 URL 干净。 */
export function templateHubQuery(tab: TemplateHubTab): Record<string, string | undefined> {
  return tab === 'param' ? { tab: undefined } : { tab }
}
