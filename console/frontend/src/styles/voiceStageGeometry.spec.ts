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

  it('舞台顶部 padding 26px，纵向 flex 撑满且顶部对齐', () => {
    const stage = rule('.v-stage')
    expect(stage).toContain('padding: 26px 18px 20px')
    expect(stage).toContain('display: flex')
    expect(stage).toContain('flex-direction: column')
    expect(stage).toContain('align-items: center')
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
    const compiled = await compileStyleAsync({
      source: scoped!.content,
      filename: 'VoiceView.vue',
      id: 'contract',
      scoped: true,
      preprocessLang: 'less'
    })
    expect(compiled.errors).toEqual([])
    expect(compiled.code).toContain('grid-template-columns: 1fr 400px')
    expect(compiled.code).toContain('@media (max-width: 1100px)')
    expect(compiled.code).toMatch(/\.v-stage\[data-v-contract\]\s*\{[^}]*height:\s*100%/)
  })
})

describe('转写区吃掉舞台剩余高度（编译产物）', () => {
  it('StageTranscript 弹性填满、内部滚动，无 300px 硬上限', async () => {
    const sfc = parse(readFileSync(join(__dirname, '../components/voice/StageTranscript.vue'), 'utf8')).descriptor
    const scoped = sfc.styles.find((style) => style.scoped)
    expect(scoped).toBeDefined()
    const compiled = await compileStyleAsync({
      source: scoped!.content,
      filename: 'StageTranscript.vue',
      id: 'contract',
      scoped: true,
      preprocessLang: 'less'
    })
    expect(compiled.errors).toEqual([])
    const st = compiled.code.match(/\.st\[data-v-contract\]\s*\{([^}]*)\}/)?.[1] ?? ''
    expect(st).toContain('flex: 1 1 auto')
    expect(st).toContain('min-height: 0')
    expect(st).toContain('overflow-y: auto')
    expect(st).not.toContain('max-height: 300px')
  })
})
