import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi, beforeEach } from 'vitest'
import App from '../App.jsx'
import { getHealth } from '../api.js'

vi.mock('../api.js', () => ({
  getHealth: vi.fn(),
}))

describe('App', () => {
  beforeEach(() => {
    vi.clearAllMocks()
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
})
