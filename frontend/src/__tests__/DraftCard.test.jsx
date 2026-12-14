import { useState } from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import DraftCard from '../components/DraftCard.jsx'

function Harness({ initialText = 'Hello world' }) {
  const [draft, setDraft] = useState({
    platform: 'x',
    text: initialText,
    limit: 280,
    hashtags: ['#Product'],
    warnings: [],
  })
  return (
    <DraftCard
      draft={draft}
      label="X"
      onTextChange={(platform, text) => setDraft((d) => ({ ...d, text }))}
    />
  )
}

describe('DraftCard', () => {
  let writeText

  beforeEach(() => {
    writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText },
      configurable: true,
    })
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('editing updates the character count', () => {
    render(<Harness />)

    expect(screen.getByText(/11 \/ 280 characters/)).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText(/draft for X/i), {
      target: { value: 'Hello world!' },
    })

    expect(screen.getByText(/12 \/ 280 characters/)).toBeInTheDocument()
  })

  it('copy sends the (edited) draft text to the clipboard and shows Copied!', async () => {
    render(<Harness />)

    fireEvent.change(screen.getByLabelText(/draft for X/i), {
      target: { value: 'Edited draft text' },
    })
    fireEvent.click(screen.getByRole('button', { name: /^copy$/i }))

    expect(await screen.findByRole('button', { name: /copied!/i })).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith('Edited draft text')
  })

  it('copy includes the hashtags and the count matches the copied text', async () => {
    const text = 'Post body with tags #Product #Startups'
    render(<Harness initialText={text} />)

    expect(screen.getByText('#Product #Startups')).toBeInTheDocument()
    expect(screen.getByText(new RegExp(`${text.length} / 280 characters`))).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /^copy$/i }))
    await screen.findByRole('button', { name: /copied!/i })

    const copied = writeText.mock.calls[0][0]
    expect(copied).toBe(text)
    expect(copied).toContain('#Product')
    expect(copied).toContain('#Startups')
    expect(copied.length).toBe(text.length)
  })

  it('Copied! state resets after a short delay', async () => {
    vi.useFakeTimers()
    render(<Harness />)

    fireEvent.click(screen.getByRole('button', { name: /^copy$/i }))
    await act(async () => {})
    expect(screen.getByRole('button', { name: /copied!/i })).toBeInTheDocument()

    act(() => {
      vi.advanceTimersByTime(2000)
    })
    expect(screen.getByRole('button', { name: /^copy$/i })).toBeInTheDocument()
  })
})
