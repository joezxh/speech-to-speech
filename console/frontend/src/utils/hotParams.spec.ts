import { describe, expect, it } from 'vitest'

import { actualForParam, buildSessionPatch, isHotPath } from './hotParams'

const fields = [
  { key: 'thresh', patch: 'audio.input.turn_detection.threshold', patchOwner: 'thresh' },
  { key: 'init_chat_prompt', patch: 'instructions', patchOwner: 'init_chat_prompt' },
  { key: 'instructions', patch: 'instructions', patchOwner: 'init_chat_prompt' },
  { key: 'voice', patch: 'audio.output.voice', patchOwner: 'voice' }
]

describe('isHotPath', () => {
  it('accepts exactly the backend whitelist paths', () => {
    expect(isHotPath('instructions')).toBe(true)
    expect(isHotPath('extensions')).toBe(true)
    expect(isHotPath('audio.input.turn_detection.threshold')).toBe(true)
    expect(isHotPath('audio.input.turn_detection.silence_duration_ms')).toBe(true)
    expect(isHotPath('audio.input.transcription.language')).toBe(true)
  })

  it('rejects everything else (voice/model are NOT hot for the backend)', () => {
    expect(isHotPath('audio.output.voice')).toBe(false)
    expect(isHotPath('model')).toBe(false)
    expect(isHotPath('vad.min_silence_ms')).toBe(false)
  })

  it('null leaves allow the whole subtree, like the backend prune', () => {
    expect(isHotPath('audio.input.turn_detection')).toBe(true)
    expect(isHotPath('audio.input.turn_detection.create_response')).toBe(true)
    expect(isHotPath('audio.input.transcription')).toBe(false)
  })
})

describe('buildSessionPatch', () => {
  it('nests whitelisted values into the session.update shape', () => {
    const { patch, rejected, overridden } = buildSessionPatch(fields, {
      thresh: 0.8,
      instructions: 'be brief'
    })
    expect(patch).toEqual({
      instructions: 'be brief',
      audio: { input: { turn_detection: { threshold: 0.8 } } }
    })
    // rejected 看的是字段本身（voice 不在热更白名单），与它有没有填值无关。
    expect(rejected).toEqual(['voice'])
    expect(overridden).toEqual([])
  })

  it('keeps the value of the only filled alias (Review Focus #1)', () => {
    const { patch } = buildSessionPatch(fields, { instructions: '人设' })
    expect(patch).toEqual({ instructions: '人设' })
  })

  it('lets the first alias win and reports the overridden one', () => {
    const { patch, overridden } = buildSessionPatch(fields, {
      init_chat_prompt: 'A',
      instructions: 'B'
    })
    expect(patch).toEqual({ instructions: 'A' })
    expect(overridden).toContain('instructions')
  })

  it('rejects non-whitelisted params instead of sending them (Review Focus #2)', () => {
    const { patch, rejected } = buildSessionPatch(fields, { voice: 'Ryan', thresh: 0.6 })
    expect(patch).toEqual({ audio: { input: { turn_detection: { threshold: 0.6 } } } })
    expect(rejected).toEqual(['voice'])
  })

  it('rejects a whitelist-out field without touching the patch', () => {
    const { patch, rejected } = buildSessionPatch(fields, { voice: 'Ryan' })
    expect(patch).toEqual({})
    expect(rejected).toEqual(['voice'])
  })
})

describe('actualForParam', () => {
  const rows = [
    { key: 'vad.min_silence_ms', actual: '450' },
    { key: 'min_silence_ms', actual: '999' },
    { key: 'llm.model_name', actual: null }
  ]

  it('prefers the exact catalog key, then the suffix match, then null', () => {
    expect(actualForParam(rows, 'vad.min_silence_ms')).toBe('450')
    expect(actualForParam(rows, 'vad.thresh')).toBeNull()
    expect(actualForParam([{ key: 'vad.thresh', actual: '0.5' }], 'vad.thresh')).toBe('0.5')
    expect(actualForParam(rows, 'llm.model_name')).toBeNull()
  })

  it('falls back to the suffix match', () => {
    expect(actualForParam([{ key: 'min_silence_ms', actual: '450' }], 'vad.min_silence_ms')).toBe('450')
  })
})