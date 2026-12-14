import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import useTheme from '../hooks/useTheme.js'
import { THEME_STORAGE_KEY } from '../constants.js'

function mockSystemTheme(matchesDark) {
  const listeners = []
  const media = {
    matches: matchesDark,
    addEventListener: vi.fn((event, handler) => {
      if (event === 'change') listeners.push(handler)
    }),
    removeEventListener: vi.fn(),
  }
  window.matchMedia = vi.fn().mockReturnValue(media)
  return { media, listeners }
}

describe('useTheme', () => {
  beforeEach(() => {
    window.localStorage.clear()
    document.documentElement.removeAttribute('data-theme')
  })

  afterEach(() => {
    vi.restoreAllMocks()
    window.localStorage.clear()
    document.documentElement.removeAttribute('data-theme')
  })

  it('defaults to the system setting (dark)', () => {
    mockSystemTheme(true)
    const { result } = renderHook(() => useTheme())

    expect(result.current.theme).toBe('dark')
    expect(result.current.isDark).toBe(true)
    expect(document.documentElement.dataset.theme).toBe('dark')
    // Not persisted until the user chooses.
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBeNull()
  })

  it('defaults to light when the system is light', () => {
    mockSystemTheme(false)
    const { result } = renderHook(() => useTheme())

    expect(result.current.theme).toBe('light')
    expect(document.documentElement.dataset.theme).toBe('light')
  })

  it('a stored choice wins over the system setting', () => {
    mockSystemTheme(true)
    window.localStorage.setItem(THEME_STORAGE_KEY, 'light')
    const { result } = renderHook(() => useTheme())

    expect(result.current.theme).toBe('light')
    expect(document.documentElement.dataset.theme).toBe('light')
  })

  it('toggling switches the theme and remembers the choice', () => {
    mockSystemTheme(false)
    const { result } = renderHook(() => useTheme())

    act(() => result.current.toggleTheme())
    expect(result.current.theme).toBe('dark')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark')

    act(() => result.current.toggleTheme())
    expect(result.current.theme).toBe('light')
    expect(document.documentElement.dataset.theme).toBe('light')
    expect(window.localStorage.getItem(THEME_STORAGE_KEY)).toBe('light')
  })

  it('follows system changes only before an explicit choice', () => {
    const { listeners } = mockSystemTheme(false)
    const { result } = renderHook(() => useTheme())
    expect(result.current.theme).toBe('light')

    act(() => listeners.forEach((handler) => handler({ matches: true })))
    expect(result.current.theme).toBe('dark')

    act(() => result.current.toggleTheme()) // explicit choice: light, stored
    act(() => listeners.forEach((handler) => handler({ matches: true })))
    expect(result.current.theme).toBe('light')
  })
})
