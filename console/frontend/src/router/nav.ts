import type { RouteRecordNormalized } from 'vue-router'

export type ShellFace = 'console' | 'voice'

/** 语音对话组里的「打开浮层」项——它们不是路由。 */
export type VoiceOverlay = 'history' | 'tools' | 'settings'

/** 侧栏图标：对应 index.html 里 `<symbol>` 去 `i-` 前缀。 */
export type NavIcon =
  | 'sliders' | 'wave' | 'history' | 'server' | 'check' | 'target' | 'wrench' | 'gear'
  | 'layers' | 'signal' | 'cpu' | 'pipeline'

export interface NavMeta {
  navGroup: 'lb' | 'front' | 'ops'
  navKey: string
  navIcon: NavIcon
  navOrder: number
  /** 可选父菜单 navKey；有值时此路由项不进入顶层 rows，而是挂到父行的 children。 */
  parentNavKey?: string
}

/** 侧栏行：`to` 是路由名；有 children 时展开为可折叠子菜单。 */
export interface NavRow {
  key: string
  icon: NavIcon
  labelKey: string
  to?: string
  children?: NavRow[]
}
export interface NavGroup { key: 'lb' | 'front' | 'ops'; rows: NavRow[] }

const GROUP_ORDER: Array<NavGroup['key']> = ['lb', 'front', 'ops']

/** 内部：构建过程中带 order 的条目。 */
interface _Entry { row: NavRow; order: number }

/**
 * 侧栏导航从路由表 `meta` 派生（spec §6.1）：`navGroup` 分桶、`navOrder` 排序，
 * 路由项受 `hasRoute` 约束。front 段的历史 / 工具 / 设置已是独立路由，
 * 不得再从别处拼一遍，否则侧栏菜单重复出现。
 *
 * `parentNavKey` 支持子菜单：子项从顶层桶取出，挂到父行的 `children`，
 * 父行保持可点击（带 `to`）同时可折叠展开。
 */
export function buildNavGroups(
  records: RouteRecordNormalized[],
  hasRoute: (name: string) => boolean
): NavGroup[] {
  const buckets: Record<NavGroup['key'], _Entry[]> = { lb: [], front: [], ops: [] }
  const childrenByParent: Record<string, _Entry[]> = {}

  for (const rec of records) {
    const m = rec.meta as unknown as NavMeta
    if (!m.navKey || !m.navGroup) continue
    if (rec.name && !hasRoute(String(rec.name))) continue
    const entry: _Entry = {
      row: { key: String(rec.name), icon: m.navIcon, labelKey: m.navKey, to: String(rec.name) },
      order: m.navOrder
    }
    if (m.parentNavKey) {
      if (!childrenByParent[m.parentNavKey]) childrenByParent[m.parentNavKey] = []
      childrenByParent[m.parentNavKey].push(entry)
    } else {
      buckets[m.navGroup].push(entry)
    }
  }

  // 排序并把 children 挂到父行
  const attachChildren = (entries: _Entry[]): NavRow[] => {
    const sorted = entries.sort((a, b) => a.order - b.order)
    return sorted.map((entry) => {
      const row = entry.row
      const kids = childrenByParent[row.labelKey]
      if (kids && kids.length > 0) {
        row.children = attachChildren(kids)
      }
      return row
    })
  }

  return GROUP_ORDER.map((key) => ({
    key,
    rows: attachChildren(buckets[key])
  })).filter((group) => group.rows.length > 0)
}
