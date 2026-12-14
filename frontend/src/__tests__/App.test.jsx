import { act, fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi, beforeEach } from 'vitest'
import App from '../App.jsx'
import { getHealth, getPlatforms, generatePosts, regeneratePost } from '../api.js'

vi.mock('../api.js', () => ({
  getHealth: vi.fn(),
  getPlatforms: vi.fn(),
  generatePosts: vi.fn(),
  regeneratePost: vi.fn(),
}))

const PLATFORMS = [
  { id: 'x', label: 'X', max_chars: 280 },
  { id: 'linkedin', label: 'LinkedIn', max_chars: 3000 },
  { id: 'instagram', label: 'Instagram', max_chars: 2200 },
]

describe('App', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    getPlatforms.mockResolvedValue({ platforms: PLATFORMS })
    generatePosts.mockResolvedValue({
      article: { text: 'Stored article', condensed: false, warnings: [] },
      source: { type: 'url', url: 'https://example.com/post', title: 'Post' },
      drafts: [],
      errors: [],
    })
    regeneratePost.mockResolvedValue({ draft: { platform: 'x', text: 'New draft', limit: 280 } })
  })

  it('renders the health status returned by the API', async () => {
    getHealth.mockResolvedValue({ status: 'ok', llm_configured: true, version: '0.1.0' })

    render(<App />)

    expect(await screen.findByText(/API: ok/)).toBeInTheDocument()
    expect(screen.getByText(/LLM configured: true/)).toBeInTheDocument()
  })

  it('shows a clear message when the API is unavailable', async () => {
    getHealth.mockRejectedValue(new Error('Network down'))

    render(<App />)

    expect(await screen.findByText(/API unavailable: Network down/)).toBeInTheDocument()
  })

  it('renders the message when generation fails', async () => {
    getHealth.mockResolvedValue({ status: 'ok', llm_configured: true, version: '0.1.0' })
    generatePosts.mockRejectedValue(
      Object.assign(new Error('Generation failed badly'), { code: 'LLM_UPSTREAM_ERROR' }),
    )

    render(<App />)
    await screen.findByLabelText(/article url/i)
    fireEvent.change(screen.getByLabelText(/article url/i), {
      target: { value: 'https://example.com/post' },
    })
    fireEvent.click(screen.getByRole('button', { name: /generate drafts/i }))

    expect(await screen.findByText(/Generation failed badly/)).toBeInTheDocument()
  })

  it('SCRAPE_BLOCKED switches to text mode, keeps the URL, and focuses the textarea', async () => {
    getHealth.mockResolvedValue({ status: 'ok', llm_configured: true, version: '0.1.0' })
    generatePosts.mockRejectedValueOnce(
      Object.assign(new Error('That page blocked automated access.'), {
        code: 'SCRAPE_BLOCKED',
        details: { fallback: 'paste_text' },
      }),
    )

    render(<App />)
    await screen.findByLabelText(/article url/i)
    fireEvent.change(screen.getByLabelText(/article url/i), {
      target: { value: 'https://example.com/blocked-post' },
    })
    fireEvent.click(screen.getByRole('button', { name: /generate drafts/i }))

    const textarea = await screen.findByLabelText(/^article text$/i)
    expect(textarea).toBeInTheDocument()
    expect(document.activeElement).toBe(textarea)
    expect(screen.getByText(/Source URL: https:\/\/example\.com\/blocked-post/)).toBeInTheDocument()

    // Resubmitting in text mode sends the pasted text plus the kept source_url.
    fireEvent.change(textarea, { target: { value: 'Pasted article body.' } })
    fireEvent.click(screen.getByRole('button', { name: /generate drafts/i }))

    expect(generatePosts).toHaveBeenLastCalledWith(
      expect.objectContaining({
        article_text: 'Pasted article body.',
        source_url: 'https://example.com/blocked-post',
      }),
    )
  })

  async function renderWithTwoDrafts() {
    getHealth.mockResolvedValue({ status: 'ok', llm_configured: true, version: '0.1.0' })
    generatePosts.mockResolvedValue({
      article: { text: 'Stored article text', condensed: false, warnings: [] },
      source: { type: 'url', url: 'https://example.com/post', title: 'Post' },
      drafts: [
        { platform: 'x', text: 'Old X draft', limit: 280, hashtags: [], warnings: [] },
        { platform: 'linkedin', text: 'LinkedIn draft', limit: 3000, hashtags: [], warnings: [] },
      ],
      errors: [],
    })
    render(<App />)
    await screen.findByLabelText(/article url/i)
    fireEvent.change(screen.getByLabelText(/article url/i), {
      target: { value: 'https://example.com/post' },
    })
    fireEvent.click(screen.getByRole('button', { name: /generate drafts/i }))
    await screen.findByLabelText(/draft for X/i)
  }

  it('regenerate replays the tone, point of view and your take from generate', async () => {
    getHealth.mockResolvedValue({ status: 'ok', llm_configured: true, version: '0.1.0' })
    generatePosts.mockResolvedValue({
      article: { text: 'Stored article text', condensed: false, warnings: [] },
      source: { type: 'url', url: 'https://example.com/post', title: 'Post' },
      drafts: [{ platform: 'x', text: 'Old X draft', limit: 280, hashtags: [], warnings: [] }],
      errors: [],
    })
    regeneratePost.mockResolvedValue({
      draft: { platform: 'x', text: 'New X draft', limit: 280, hashtags: [], warnings: [] },
    })

    render(<App />)
    await screen.findByLabelText(/article url/i)
    fireEvent.change(screen.getByLabelText(/article url/i), {
      target: { value: 'https://example.com/post' },
    })
    fireEvent.change(screen.getByLabelText(/^Tone$/i), { target: { value: 'casual' } })
    fireEvent.change(screen.getByLabelText(/point of view/i), { target: { value: 'shared' } })
    fireEvent.change(screen.getByLabelText(/your take/i), {
      target: { value: 'Worth sharing with my team.' },
    })
    fireEvent.click(screen.getByRole('button', { name: /generate drafts/i }))
    await screen.findByLabelText(/draft for X/i)

    fireEvent.click(screen.getByRole('button', { name: /^regenerate$/i }))
    expect(await screen.findByDisplayValue('New X draft')).toBeInTheDocument()
    expect(regeneratePost).toHaveBeenCalledWith(
      expect.objectContaining({
        tone: 'casual',
        point_of_view: 'shared',
        your_take: 'Worth sharing with my team.',
      }),
    )
  })

  it('regenerating one draft replaces only that card', async () => {
    await renderWithTwoDrafts()
    regeneratePost.mockResolvedValue({
      draft: { platform: 'x', text: 'New X draft', limit: 280, hashtags: [], warnings: [] },
    })

    fireEvent.click(screen.getAllByRole('button', { name: /^regenerate$/i })[0])

    expect(await screen.findByDisplayValue('New X draft')).toBeInTheDocument()
    expect(screen.getByLabelText(/draft for LinkedIn/i)).toHaveValue('LinkedIn draft')
    expect(regeneratePost).toHaveBeenCalledWith(
      expect.objectContaining({
        article_text: 'Stored article text',
        platform: 'x',
        source_url: 'https://example.com/post',
        previous_draft: 'Old X draft',
      }),
    )
  })

  it('shows a per-card loading state while regenerating', async () => {
    await renderWithTwoDrafts()
    let resolveRegenerate
    regeneratePost.mockReturnValue(
      new Promise((resolve) => {
        resolveRegenerate = resolve
      }),
    )

    fireEvent.click(screen.getAllByRole('button', { name: /^regenerate$/i })[0])

    const loadingButton = await screen.findByRole('button', { name: /regenerating/i })
    expect(loadingButton).toBeDisabled()

    await act(async () => {
      resolveRegenerate({
        draft: { platform: 'x', text: 'Fresh X draft', limit: 280, hashtags: [], warnings: [] },
      })
    })
    expect(await screen.findByDisplayValue('Fresh X draft')).toBeInTheDocument()
  })

  it('a failed regenerate keeps the old draft and shows an error', async () => {
    await renderWithTwoDrafts()
    regeneratePost.mockRejectedValue(new Error('Regenerate failed badly'))

    fireEvent.click(screen.getAllByRole('button', { name: /^regenerate$/i })[0])

    expect(await screen.findByText(/Regenerate failed badly/)).toBeInTheDocument()
    expect(screen.getByLabelText(/draft for X/i)).toHaveValue('Old X draft')
    expect(screen.getByLabelText(/draft for LinkedIn/i)).toHaveValue('LinkedIn draft')
  })

  it('theme toggle at the top switches themes and persists the choice', async () => {
    window.localStorage.clear()
    getHealth.mockResolvedValue({ status: 'ok', llm_configured: true, version: '0.1.0' })

    render(<App />)
    const toggle = await screen.findByRole('button', { name: /switch to dark mode/i })
    expect(toggle).toHaveAttribute('aria-pressed', 'false')
    expect(document.documentElement.dataset.theme).toBe('light')

    fireEvent.click(toggle)

    expect(
      await screen.findByRole('button', { name: /switch to light mode/i }),
    ).toHaveAttribute('aria-pressed', 'true')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(window.localStorage.getItem('postforge-theme')).toBe('dark')
  })
})
