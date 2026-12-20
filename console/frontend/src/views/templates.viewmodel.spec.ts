import { describe, expect, it } from 'vitest'

import {
  resolveTemplateHubTab,
  templateHubQuery,
  TEMPLATE_HUB_TABS
} from './templates.viewmodel'

describe('templates.viewmodel · 聚合页 Tab 与路由 query 同步', () => {
  it('只有 param / pipeline 两个合法 Tab', () => {
    expect(TEMPLATE_HUB_TABS).toEqual(['param', 'pipeline'])
  })

  it('query.tab=pipeline 解析为管线模板 Tab', () => {
    expect(resolveTemplateHubTab('pipeline')).toBe('pipeline')
  })

  it('缺省 / 非法值 / 数组首值异常时回退参数模板 Tab', () => {
    expect(resolveTemplateHubTab(undefined)).toBe('param')
    expect(resolveTemplateHubTab('')).toBe('param')
    expect(resolveTemplateHubTab('nope')).toBe('param')
    expect(resolveTemplateHubTab(['pipeline', 'param'])).toBe('pipeline')
    expect(resolveTemplateHubTab(['bad'])).toBe('param')
  })

  it('兼容旧链接 ?tab=templates → pipeline Tab', () => {
    expect(resolveTemplateHubTab('templates')).toBe('pipeline')
  })

  it('默认 Tab 不写 query，pipeline Tab 写入 tab=pipeline', () => {
    expect(templateHubQuery('param')).toEqual({ tab: undefined })
    expect(templateHubQuery('pipeline')).toEqual({ tab: 'pipeline' })
  })
})
