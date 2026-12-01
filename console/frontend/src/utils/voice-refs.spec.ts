import { beforeEach, describe, expect, it, vi } from 'vitest'

import { listVoiceBackends } from '@/api/voices'
import type { VoiceBackend, VoiceRow } from '@/types/voice-library'
import { bindPatch, bindings, conflicts, ensureBackends, selectable, voiceIdIn, voiceSlot } from './voice-refs'

vi.mock('@/api/voices', () => ({ listVoiceBackends: vi.fn() }))

function voice(overrides: Partial<VoiceRow> = {}): VoiceRow {
  return {
    id: '01JABCDEFG',
    name: '嘉嘉',
    source: 'clone',
    backend: 'qwen3',
    language: 'zh',
    status: 'ready',
    audioSeconds: 8,
    createdAt: '2026-10-25T00:00:00Z',
    createdBy: 'alice',
    refCount: 0,
    usedBy: { profiles: [], versions: 0 },
    ...overrides
  }
}

/** Mirrors the registry-derived `/voices/backends` payload (spec §6). */
const fixture: VoiceBackend[] = [
  {
    backend: 'qwen3',
    stage: 'tts',
    catalogued: true,
    sources: ['builtin', 'clone', 'design'],
    fields: {
      speaker: 'qwen3_tts_speaker',
      refAudio: 'qwen3_tts_ref_audio',
      refText: 'qwen3_tts_ref_text',
      refSpk: 'qwen3_tts_ref_spk',
      refRvq: 'qwen3_tts_ref_rvq',
      instruct: 'qwen3_tts_instruct'
    },
    bindings: {
      builtin: { speaker: 'qwen3_tts_speaker' },
      clone: {
        refAudio: 'qwen3_tts_ref_audio',
        refText: 'qwen3_tts_ref_text',
        refSpk: 'qwen3_tts_ref_spk',
        refRvq: 'qwen3_tts_ref_rvq'
      },
      design: { instruct: 'qwen3_tts_instruct' }
    },
    clearSpeakerOnClone: 'qwen3_tts_speaker',
    notes: ''
  },
  {
    backend: 'openai_compatible',
    stage: 'tts',
    catalogued: true,
    sources: ['builtin', 'design'],
    fields: {
      speaker: 'openai_tts_voice',
      instruct: 'openai_tts_instructions',
      taskType: 'openai_tts_task_type'
    },
    bindings: {
      builtin: { speaker: 'openai_tts_voice' },
      design: { instruct: 'openai_tts_instructions', taskType: 'openai_tts_task_type' }
    },
    clearSpeakerOnClone: null,
    notes: ''
  },
  {
    backend: 'kokoro',
    stage: 'tts',
    catalogued: true,
    sources: ['builtin'],
    fields: { speaker: 'kokoro_voice', language: 'kokoro_lang_code' },
    bindings: { builtin: { speaker: 'kokoro_voice', language: 'kokoro_lang_code' } },
    clearSpeakerOnClone: null,
    notes: ''
  },
  {
    backend: 'firered-tts3',
    stage: 'tts',
    catalogued: true,
    sources: ['clone'],
    fields: {
      refAudio: 'firered_tts3_ref_audio',
      refText: 'firered_tts3_ref_text'
    },
    bindings: {
      clone: {
        refAudio: 'firered_tts3_ref_audio',
        refText: 'firered_tts3_ref_text'
      }
    },
    clearSpeakerOnClone: null,
    notes: 'no builtin voices'
  }
]

const CACHE = '/app/data/voices/'

beforeEach(async () => {
  vi.mocked(listVoiceBackends).mockResolvedValue({ list: fixture })
  await ensureBackends(true)
})

describe('bindings', () => {
  it('is registry-derived, so clone on kokoro/openai is simply absent', () => {
    expect(bindings('builtin', 'qwen3')).toEqual({ speaker: 'qwen3_tts_speaker' })
    expect(bindings('clone', 'kokoro')).toBeNull()
    expect(bindings('clone', 'openai_compatible')).toBeNull()
    expect(bindings('design', 'kokoro')).toBeNull()
  })
})

describe('bindPatch', () => {
  it('uses spk + rvq once ready, and refAudio before that — never both', () => {
    const fields = bindings('clone', 'qwen3')!
    const ready = bindPatch(voice(), fields, CACHE)
    expect(ready).toEqual({
      qwen3_tts_speaker: null,
      qwen3_tts_ref_spk: '/app/data/voices/01JABCDEFG/spk.npy',
      qwen3_tts_ref_rvq: '/app/data/voices/01JABCDEFG/rvq.npy',
      qwen3_tts_ref_text: ''
    })

    const pending = bindPatch(voice({ status: 'failed' }), fields, CACHE)
    expect(pending).toEqual({
      qwen3_tts_speaker: null,
      qwen3_tts_ref_audio: '/app/data/voices/01JABCDEFG/ref.wav',
      qwen3_tts_ref_text: ''
    })
    expect(pending).not.toHaveProperty('qwen3_tts_ref_spk')
  })

  it('falls back to refAudio for a ready clone whose backend declares no refSpk (firered)', () => {
    const fields = bindings('clone', 'firered-tts3')!
    // firered only exposes refAudio/refText — a ready clone must NOT emit
    // {undefined: ...}/spk/rvq; it must write firered_tts3_ref_audio.
    expect(fields).not.toHaveProperty('refSpk')
    expect(bindPatch(voice({ backend: 'firered-tts3', refText: '你好' }), fields, CACHE)).toEqual({
      firered_tts3_ref_audio: '/app/data/voices/01JABCDEFG/ref.wav',
      firered_tts3_ref_text: '你好'
    })
  })

  it('binds a builtin by name and a design by instruction', () => {
    expect(bindPatch(voice({ source: 'builtin', name: 'Aiden' }), bindings('builtin', 'qwen3')!, CACHE)).toEqual({
      qwen3_tts_speaker: 'Aiden'
    })
    expect(
      bindPatch(voice({ source: 'design', instruct: '低沉的男声' }), bindings('design', 'qwen3')!, CACHE)
    ).toEqual({ qwen3_tts_instruct: '低沉的男声' })
  })
})

describe('conflicts', () => {
  it('reports both the mutual exclusion and the missing rvq dependency', () => {
    expect(
      conflicts({
        qwen3_tts_ref_audio: '/a.wav',
        qwen3_tts_ref_spk: '/a.npy',
        qwen3_tts_ref_rvq: '/a.npy'
      })
    ).toEqual([
      { field: 'qwen3_tts_ref_spk', with: 'qwen3_tts_ref_audio' },
      { field: 'qwen3_tts_ref_rvq', reason: 'requires_spk_and_text' }
    ])
  })
})

describe('voiceSlot', () => {
  it('maps the voice fields to three slots, so one backend gets three pickers', () => {
    const slots = [
      voiceSlot('qwen3_tts_speaker'),
      voiceSlot('qwen3_tts_ref_spk'),
      voiceSlot('qwen3_tts_ref_audio'),
      voiceSlot('qwen3_tts_ref_text'),
      voiceSlot('qwen3_tts_instruct'),
      voiceSlot('qwen3_tts_ref_cache_dir'),
      voiceSlot('vad.thresh')
    ]
    expect(slots).toEqual(['builtin', 'clone', 'clone', 'clone', 'design', null, null])
    expect(new Set(slots.filter((slot) => slot !== null)).size).toBe(3)
  })
})

describe('selectable', () => {
  it('only offers ready voices of the same backend', () => {
    const rows = [
      voice(),
      voice({ id: 'B', status: 'precomputing' }),
      voice({ id: 'C', backend: 'kokoro' })
    ]
    expect(selectable(rows, 'qwen3').map((row) => row.id)).toEqual(['01JABCDEFG'])
  })
})

describe('voiceIdIn', () => {
  it('reads the id back out of a bound path, and refuses anything else', () => {
    expect(voiceIdIn('/app/data/voices/01JABCDEFG/spk.npy')).toBe('01JABCDEFG')
    expect(voiceIdIn('D:\\data\\voices\\X1\\ref.wav')).toBe('X1')
    expect(voiceIdIn('Aiden')).toBeNull()
    expect(voiceIdIn(null)).toBeNull()
  })
})

describe('cache not loaded', () => {
  it('returns null / empty without throwing when the backend list is empty', async () => {
    vi.mocked(listVoiceBackends).mockResolvedValue({ list: [] })
    await ensureBackends(true)
    expect(bindings('builtin', 'qwen3')).toBeNull()
    expect(voiceSlot('qwen3_tts_speaker')).toBeNull()
    // bindPatch still runs off the passed fields; clone clear simply no-ops.
    expect(bindPatch(voice({ source: 'builtin', name: 'A' }), { speaker: 'x' }, CACHE)).toEqual({ x: 'A' })
  })
})
