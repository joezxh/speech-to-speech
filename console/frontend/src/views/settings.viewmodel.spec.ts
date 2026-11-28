import { describe, expect, it } from 'vitest'

import {
  initialValues,
  liveValue,
  overTextareaLimit,
  visibleFields,
  voiceOptions
} from './settings.viewmodel'
import type { FrontField } from '@/api/settings'

const field = (over: Partial<FrontField>): FrontField => ({
  key: 'thresh', group: 'vad', type: 'number', hot: true,
  patch: 'audio.input.turn_detection.threshold', catalogKey: 'vad.thresh',
  src: '', default: 0.6, min: 0, max: 1, step: 0.05, opts: null,
  labelKey: 'tpl.field.thresh.label', hintKey: 'tpl.field.thresh.hint',
  platform: ['gpu', 'cpu'], patchOwner: 'thresh',
  ...over
})

describe('settings viewmodel', () => {
  it('falls back to the default for a missing value', () => {
    expect(initialValues([field({})], {}).thresh).toBe(0.6)
  })

  it('keeps the saved value', () => {
    expect(initialValues([field({})], { thresh: 0.8 }).thresh).toBe(0.8)
  })

  it('filters the fields by the machine platform', () => {
    const fields = [field({ key: 'a', platform: ['gpu'] }), field({ key: 'b', platform: ['cpu'] })]
    expect(visibleFields(fields, 'gpu').map((f) => f.key)).toEqual(['a'])
    expect(visibleFields(fields, 'cpu').map((f) => f.key)).toEqual(['b'])
  })

  it('lists only the ready voices', () => {
    expect(voiceOptions([{ id: 'v1', status: 'ready' }, { id: 'v2', status: 'failed' }])).toEqual(['v1'])
  })

  it('prefers the machine actual value over the saved one', () => {
    const rows = [{ key: 'vad.thresh', actual: '0.9', expected: '0.6' }]
    expect(liveValue(field({}), rows, 0.8)).toBe('0.9')
  })

  it('falls back to the saved value when the machine has no actual', () => {
    const rows = [{ key: 'vad.thresh', actual: null, expected: null }]
    expect(liveValue(field({}), rows, 0.8)).toBe(0.8)
  })

  it('flags a prompt over two thousand characters', () => {
    const prompt = field({ key: 'init_chat_prompt', type: 'textarea', default: '' })
    expect(overTextareaLimit([prompt], { init_chat_prompt: 'x'.repeat(2000) })).toBe(false)
    expect(overTextareaLimit([prompt], { init_chat_prompt: 'x'.repeat(2001) })).toBe(true)
  })

  it('does not flag a long number field', () => {
    expect(overTextareaLimit([field({})], { thresh: 0.6 })).toBe(false)
  })
})