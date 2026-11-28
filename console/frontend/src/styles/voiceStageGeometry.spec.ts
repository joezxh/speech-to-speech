// @vitest-environment node
// 语音舞台几何契约：编译 Less 后对构建产物断言（不是源码 grep），锁定原型 128px 球体与 26px 顶部间距。
import { readFileSync } from 'node:fs'
import { join } from 'path'

import { compileStyleAsync, parse } from '@vue/compiler-sfc'
// @ts-expect-error 项目未装 @types/less，测试只需要 render 的 css 字段
import less from 'less'
import { describe, expect, it } from 'vitest'

const source = readFileSync(join(__dirname, 'voice.less'), 'utf8')
const { css } = await less.render(source)

const rule = (selector: string): string => {
  const match = css.match(new RegExp(`${selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s*\\{([^}]*)\\}`))
  return match?.[1] ?? ''
}

describe('语音舞台原型几何（Less 编译产物）', () => {
  it('球体固定 128px、圆形、下方留 16px', () => {
    const orb = rule('.v-orb')
    expect(orb).toContain('width: 128px')
    expect(orb).toContain('border-radius: 50%')
    expect(orb).toContain('margin: 0 auto 16px')
  })

  it('舞台顶部 padding 26px 且不做垂直居中', () => {
    const stage = rule('.v-stage')
    expect(stage).toContain('padding: 26px 18px 20px')
    expect(stage).toContain('align-content: start')
  })

  it('四态播放原型呼吸动画', () => {
    expect(css).toContain('@keyframes breathe')
    expect(css).toContain('.v-orb[data-state="listening"]')
    expect(css).toContain('.v-orb[data-state="processing"]')
    expect(css).toContain('.v-orb[data-state="ai-speaking"]')
  })
})

describe('右栏宽度（VoiceView scoped style 编译产物）', () => {
  it('1fr + 400px，且保留 ≤1100px 单列回退', async () => {
    const sfc = parse(readFileSync(join(__dirname, '../views/VoiceView.vue'), 'utf8')).descriptor
    const scoped = sfc.styles.find((style) => style.scoped && style.lang === 'less')
    expect(scoped).toBeDefined()
    const compiled = await compileStyleAsync({ source: scoped!.content, filename: 'VoiceView.vue', id: 'contract' })
    expect(compiled.code).toContain('grid-template-columns: 1fr 400px')
    expect(compiled.code).toContain('@media (max-width: 1100px)')
  })
})
