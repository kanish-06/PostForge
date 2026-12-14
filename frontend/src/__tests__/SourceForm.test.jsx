import { useState } from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import SourceForm from '../components/SourceForm.jsx'

const PLATFORMS = [
  { id: 'x', label: 'X', max_chars: 280 },
  { id: 'linkedin', label: 'LinkedIn', max_chars: 3000 },
]

function Harness({ onSubmit }) {
  const [mode, setMode] = useState('url')
  const [url, setUrl] = useState('')
  const [text, setText] = useState('')
  const [selected, setSelected] = useState(['x'])
  const [tone, setTone] = useState('neutral')
  const [pointOfView, setPointOfView] = useState('summary')
  const [yourTake, setYourTake] = useState('')
  return (
    <SourceForm
      platforms={PLATFORMS}
      mode={mode}
      onModeChange={setMode}
      url={url}
      onUrlChange={setUrl}
      text={text}
      onTextChange={setText}
      sourceUrl=""
      selectedPlatforms={selected}
      onTogglePlatform={(id, checked) =>
        setSelected((current) => (checked ? [...current, id] : current.filter((p) => p !== id)))
      }
      tone={tone}
      onToneChange={setTone}
      pointOfView={pointOfView}
      onPointOfViewChange={setPointOfView}
      yourTake={yourTake}
      onYourTakeChange={setYourTake}
      onSubmit={onSubmit}
      isSubmitting={false}
    />
  )
}

describe('SourceForm', () => {
  it('disables submit on an empty form', () => {
    render(<Harness onSubmit={vi.fn()} />)
    expect(screen.getByRole('button', { name: /generate drafts/i })).toBeDisabled()
  })

  it('URL mode sends url', () => {
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)

    fireEvent.change(screen.getByLabelText(/article url/i), {
      target: { value: 'https://example.com/post' },
    })
    fireEvent.click(screen.getByRole('button', { name: /generate drafts/i }))

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ url: 'https://example.com/post', platforms: ['x'] }),
    )
    expect(onSubmit.mock.calls[0][0].article_text).toBeNull()
  })

  it('text mode sends article_text', () => {
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)

    fireEvent.click(screen.getByLabelText(/paste article text/i))
    fireEvent.change(screen.getByLabelText(/^article text$/i), {
      target: { value: 'A pasted article body.' },
    })
    fireEvent.click(screen.getByRole('button', { name: /generate drafts/i }))

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ article_text: 'A pasted article body.', platforms: ['x'] }),
    )
    expect(onSubmit.mock.calls[0][0].url).toBeNull()
  })

  it('shows a hint and stays disabled for a non-http URL', () => {
    render(<Harness onSubmit={vi.fn()} />)

    fireEvent.change(screen.getByLabelText(/article url/i), {
      target: { value: 'ftp://example.com/post' },
    })

    expect(screen.getByText(/starting with http/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /generate drafts/i })).toBeDisabled()
  })

  it('all controls are native and keyboard-focusable', () => {
    render(<Harness onSubmit={vi.fn()} />)

    const urlInput = screen.getByLabelText(/article url/i)
    fireEvent.change(urlInput, { target: { value: 'https://example.com/post' } })
    const checkbox = screen.getByLabelText(/^X/)
    const submit = screen.getByRole('button', { name: /generate drafts/i })

    expect(urlInput.tagName).toBe('INPUT')
    expect(checkbox.type).toBe('checkbox')
    expect(submit.type).toBe('submit')

    for (const control of [urlInput, checkbox, submit]) {
      control.focus()
      expect(document.activeElement).toBe(control)
    }
  })

  it('tone and point of view default to Neutral / Summarize the article', () => {
    render(<Harness onSubmit={vi.fn()} />)

    expect(screen.getByLabelText(/^Tone$/i)).toHaveValue('neutral')
    expect(screen.getByLabelText(/point of view/i)).toHaveValue('summary')
    expect(screen.getByLabelText(/your take/i)).toHaveValue('')
  })

  it('sends the chosen tone, point of view and trimmed your take', () => {
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)

    fireEvent.change(screen.getByLabelText(/article url/i), {
      target: { value: 'https://example.com/post' },
    })
    fireEvent.change(screen.getByLabelText(/^Tone$/i), { target: { value: 'casual' } })
    fireEvent.change(screen.getByLabelText(/point of view/i), { target: { value: 'shared' } })
    fireEvent.change(screen.getByLabelText(/your take/i), {
      target: { value: '  Worth sharing with my team.  ' },
    })
    fireEvent.click(screen.getByRole('button', { name: /generate drafts/i }))

    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        tone: 'casual',
        point_of_view: 'shared',
        your_take: 'Worth sharing with my team.',
      }),
    )
  })

  it('your take is capped at 500 characters with a counter', () => {
    render(<Harness onSubmit={vi.fn()} />)

    const take = screen.getByLabelText(/your take/i)
    expect(take.maxLength).toBe(500)

    fireEvent.change(take, { target: { value: 'abc' } })
    expect(screen.getByText('3/500 characters')).toBeInTheDocument()
  })

  it('stays disabled when no platform is selected', () => {
    render(<Harness onSubmit={vi.fn()} />)

    fireEvent.change(screen.getByLabelText(/article url/i), {
      target: { value: 'https://example.com/post' },
    })
    fireEvent.click(screen.getByLabelText(/^X/))

    expect(screen.getByRole('button', { name: /generate drafts/i })).toBeDisabled()
  })
})
