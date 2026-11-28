// @vitest-environment node
// 摘录列省略号契约：编译 SFC scoped style 后断言，避免只测源码文本。
import { readFileSync } from 'node:fs'
import { join } from 'path'

import { compileStyleAsync, parse } from '@vue/compiler-sfc'
import { describe, expect, it } from 'vitest'

const sfc = parse(readFileSync(join(__dirname, 'HistoryView.vue'), 'utf8')).descriptor
const scoped = sfc.styles.find((style) => style.scoped)
expect(scoped).toBeDefined()
const { code, errors } = await compileStyleAsync({
  source: scoped!.content,
  filename: 'HistoryView.vue',
  id: 'contract',
  scoped: true,
  preprocessLang: 'less'
})

const rule = (selector: string): string =>
  code.match(new RegExp(`${selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\[data-v-contract\\]\\s*\\{([^}]*)\\}`))?.[1] ?? ''

describe('HistoryView 摘录列 CSS 契约', () => {
  it('编译无错且表格固定列宽', () => {
    expect(errors).toEqual([])
    expect(rule('.hv__tbl--list')).toContain('table-layout: fixed')
    expect(rule('.hv__tbl--list')).toContain('min-width: 1242px')
  })

  it('cell-clip 单行省略', () => {
    const cell = rule('.cell-clip')
    expect(cell).toContain('overflow: hidden')
    expect(cell).toContain('text-overflow: ellipsis')
    expect(cell).toContain('white-space: nowrap')
  })
})
