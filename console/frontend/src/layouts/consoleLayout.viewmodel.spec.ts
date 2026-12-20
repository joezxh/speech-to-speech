// @vitest-environment node
// 外壳滚动契约：只有对话舞台禁滚，其余 voice-face 页（历史/工具/设置）必须能随内容出现滚动条。
import { readFileSync } from 'node:fs'
import { join } from 'path'

import { compileStyleAsync, parse } from '@vue/compiler-sfc'
import { describe, expect, it } from 'vitest'

import { contextMenuPosition, nextRovingIndex, shellContentClass } from './consoleLayout.viewmodel'

describe('shellContentClass', () => {
  it('对话页锁舞台高度，历史页不锁', () => {
    expect(shellContentClass('voice')).toEqual({ 'shell__content--stage': true })
    expect(shellContentClass('history')).toEqual({ 'shell__content--stage': false })
    expect(shellContentClass(undefined)).toEqual({ 'shell__content--stage': false })
  })
})

describe('nextRovingIndex', () => {
  it('标签栏左右方向循环移动', () => {
    expect(nextRovingIndex(0, 3, 'ArrowRight')).toBe(1)
    expect(nextRovingIndex(2, 3, 'ArrowRight')).toBe(0)
    expect(nextRovingIndex(0, 3, 'ArrowLeft')).toBe(2)
    expect(nextRovingIndex(1, 3, 'ArrowLeft')).toBe(0)
  })

  it('菜单上下方向、Home 和 End 移动', () => {
    expect(nextRovingIndex(-1, 3, 'ArrowDown')).toBe(0)
    expect(nextRovingIndex(2, 3, 'ArrowDown')).toBe(0)
    expect(nextRovingIndex(0, 3, 'ArrowUp')).toBe(2)
    expect(nextRovingIndex(1, 3, 'Home')).toBe(0)
    expect(nextRovingIndex(0, 3, 'End')).toBe(2)
  })

  it('忽略无关按键和空集合', () => {
    expect(nextRovingIndex(0, 3, 'Enter')).toBeNull()
    expect(nextRovingIndex(0, 0, 'ArrowRight')).toBeNull()
  })
})

describe('contextMenuPosition', () => {
  it('把溢出视口的菜单收回安全边距内', () => {
    expect(contextMenuPosition({ left: 900, bottom: 760 }, { width: 1024, height: 768 })).toEqual({
      x: 776,
      y: 590
    })
  })

  it('极小视口也保留 8px 边距', () => {
    expect(contextMenuPosition({ left: -20, bottom: 120 }, { width: 320, height: 240 })).toEqual({
      x: 8,
      y: 62
    })
  })
})

const sfc = parse(readFileSync(join(__dirname, 'ConsoleLayout.vue'), 'utf8')).descriptor
const scoped = sfc.styles.find((style) => style.scoped)

const { code, errors } = await compileStyleAsync({
  source: scoped!.content,
  filename: 'ConsoleLayout.vue',
  id: 'contract',
  scoped: true,
  preprocessLang: 'less'
})

describe('ConsoleLayout 滚动样式', () => {
  it('内容区默认可滚动，仅舞台页隐藏自身滚动', () => {
    expect(errors).toEqual([])
    expect(code).toMatch(/\.shell__content\[data-v-contract\]\s*\{[^}]*overflow:\s*auto/)
    // 样式已改为 data-face 修饰（--stage 类仍由 viewmodel 产出，滚动语义等价）。
    const selector = ".shell[data-face='voice'] .shell__content[data-v-contract] {"
    const index = code.indexOf(selector)
    expect(index).toBeGreaterThanOrEqual(0)
    expect(code.slice(index, index + 500)).toContain('overflow: hidden')
  })
})
