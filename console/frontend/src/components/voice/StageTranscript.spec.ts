// @vitest-environment jsdom
// StageTranscript（对话图标下方的持久双侧转写，对齐原型 .transcript）。
// 挂载手法沿用 HistoryView.spec.ts（createApp 手挂 + 手动 unmount）。
import { createApp, defineComponent, h, nextTick, ref } from 'vue'
import { afterEach, describe, expect, it } from 'vitest'

import i18n from '@/i18n'
import StageTranscript from './StageTranscript.vue'
import type { TranscriptEntry } from '@/features/voice/types'

const entry = (overrides: Partial<TranscriptEntry>): TranscriptEntry => ({
  key: 'a:1',
  role: 'assistant',
  text: '',
  partial: false,
  ...overrides
})

let roots: HTMLDivElement[] = []

function mountComp(entries: TranscriptEntry[]) {
  const root = document.createElement('div')
  document.body.appendChild(root)
  roots.push(root)
  const app = createApp(defineComponent({ render: () => h(StageTranscript, { entries }) }))
  app.use(i18n)
  app.mount(root)
  return root
}

afterEach(() => {
  roots.splice(0).forEach((root) => root.remove())
})

describe('StageTranscript 对齐原型 .bubble 两侧分布', () => {
  it('最新消息置顶：渲染顺序为 tool → assistant → user，两侧对齐不变', async () => {
    const root = mountComp([
      entry({ key: 'u:1', role: 'user', text: '你好' }),
      entry({ key: 'a:1', role: 'assistant', text: '你好，需要什么帮助？' }),
      entry({ key: 't:1', role: 'tool', text: 'search(天气)' })
    ])
    await nextTick()
    const rows = Array.from(root.querySelectorAll('[data-role]'))
    expect(rows.map((row) => (row as HTMLElement).dataset.role)).toEqual(['tool', 'assistant', 'user'])
    expect(rows[0].className).toContain('st__bubble--tool')
    expect(rows[1].className).toContain('st__bubble--assistant')
    expect(rows[2].className).toContain('st__bubble--user')
    expect(rows[2].textContent).toContain('你好')
  })

  it('partial 同 key 连续更新不重挂载行、不丢 caret、不重置滚动', async () => {
    const entries = ref<TranscriptEntry[]>([
      entry({ key: 'a:1', role: 'assistant', text: '正在回复', partial: true }),
      entry({ key: 'u:1', role: 'user', text: '你好' })
    ])
    const root = document.createElement('div')
    document.body.appendChild(root)
    roots.push(root)
    const app = createApp(defineComponent({ render: () => h(StageTranscript, { entries: entries.value }) }))
    app.use(i18n)
    app.mount(root)
    await nextTick()
    const box = root.querySelector('.st') as HTMLElement
    const before = root.querySelector('[data-role="assistant"]') as HTMLElement
    box.scrollTop = 20

    entries.value = [{ ...entries.value[0], text: '正在回复更多' }, entries.value[1]]
    await nextTick()
    const after = root.querySelector('[data-role="assistant"]') as HTMLElement
    expect(after).toBe(before)
    expect(after.textContent).toContain('正在回复更多')
    expect(after.querySelector('.st__caret')).toBeTruthy()
    expect(Array.from(root.querySelectorAll('[data-role]')).map((row) => (row as HTMLElement).dataset.role)).toEqual([
      'user',
      'assistant'
    ])
    expect(box.scrollTop).toBe(20)
  })

  it('新消息到达后滚动回顶部', async () => {
    const entries = ref<TranscriptEntry[]>([
      entry({ key: 'u:1', role: 'user', text: '旧消息' })
    ])
    const root = document.createElement('div')
    document.body.appendChild(root)
    roots.push(root)
    const app = createApp(defineComponent({ render: () => h(StageTranscript, { entries: entries.value }) }))
    app.use(i18n)
    app.mount(root)
    await nextTick()
    const box = root.querySelector('.st') as HTMLElement
    box.scrollTop = 50
    expect(box.scrollTop).toBe(50)
    entries.value = [...entries.value, entry({ key: 'a:1', role: 'assistant', text: '新消息' })]
    await nextTick()
    expect(box.scrollTop).toBe(0)
  })

  it('空通话只渲染居中 meta 提示', async () => {
    const root = mountComp([])
    await nextTick()
    expect(root.querySelector('.st__meta')).toBeTruthy()
    expect(root.querySelector('[data-role]')).toBeNull()
  })

  it('partial 行带输入省略标记', async () => {
    const root = mountComp([entry({ key: 'u:1', role: 'user', text: '正在说', partial: true })])
    await nextTick()
    expect(root.querySelector('[data-partial="true"]')).toBeTruthy()
  })
})
