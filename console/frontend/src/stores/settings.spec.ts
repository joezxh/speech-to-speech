import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import { settingsApi } from '@/api/settings'
import { useFrontSettingsStore } from './settings'

vi.mock('@/api/settings', () => ({
  settingsApi: {
    getFront: vi.fn(),
    putFront: vi.fn(),
    resetFront: vi.fn()
  }
}))

const mocked = vi.mocked(settingsApi)

const snapshot = {
  fields: [
    {
      key: 'thresh', group: 'vad', type: 'number' as const, hot: true,
      patch: 'audio.input.turn_detection.threshold', catalogKey: 'vad.thresh',
      src: '§2.2', default: 0.6, min: 0, max: 1, step: 0.05, opts: null,
      labelKey: 'tpl.field.thresh.label', hintKey: 'tpl.field.thresh.hint',
      platform: ['gpu'], patchOwner: 'thresh'
    }
  ],
  values: { thresh: 0.6 },
  defaults: { thresh: 0.6 },
  updatedAt: null,
  updatedBy: null
}

describe('front settings store', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    setActivePinia(createPinia())
  })

  it('load keeps the catalog and the values', async () => {
    mocked.getFront.mockResolvedValue(snapshot)
    const store = useFrontSettingsStore()
    await store.load()
    expect(store.fields).toHaveLength(1)
    expect(store.values.thresh).toBe(0.6)
    expect(store.error).toBeNull()
  })

  it('save stores the returned values', async () => {
    mocked.getFront.mockResolvedValue(snapshot)
    mocked.putFront.mockResolvedValue({
      ...snapshot, values: { thresh: 0.8 }, applied: ['thresh']
    })
    const store = useFrontSettingsStore()
    await store.load()
    await store.save({ thresh: 0.8 })
    expect(mocked.putFront).toHaveBeenCalledWith({ thresh: 0.8 })
    expect(store.values.thresh).toBe(0.8)
  })

  it('reset falls back to the defaults', async () => {
    mocked.getFront.mockResolvedValue(snapshot)
    mocked.resetFront.mockResolvedValue({
      values: { thresh: 0.6 }, applied: [], updatedAt: null, updatedBy: null
    })
    const store = useFrontSettingsStore()
    await store.load()
    await store.reset()
    expect(store.values.thresh).toBe(0.6)
  })

  it('a failing load records the error', async () => {
    mocked.getFront.mockRejectedValue(new Error('boom'))
    const store = useFrontSettingsStore()
    await store.load()
    expect(store.error).not.toBeNull()
  })
})
