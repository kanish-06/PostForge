import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import VoiceProfilePanel from '../components/VoiceProfilePanel.jsx'
import useVoiceProfile from '../hooks/useVoiceProfile.js'
import { createVoiceProfile } from '../api.js'

vi.mock('../api.js', () => ({
  createVoiceProfile: vi.fn(),
}))

const PROFILE = {
  tone: 'Warm and direct',
  sentence_length: 'Mostly short sentences',
  formatting_habits: ['Short paragraphs'],
  emoji_use: 'Rarely, at most one',
  hashtag_use: 'Two or three topical tags at the end',
  typical_openings: ['A plainspoken observation'],
  typical_endings: ['A short takeaway'],
  favoured_words: ['plainly'],
}

function Harness() {
  const voice = useVoiceProfile()
  return (
    <VoiceProfilePanel
      profile={voice.profile}
      onProfileChange={voice.updateProfile}
      onDeleteProfile={voice.deleteProfile}
      voiceEnabled={voice.voiceEnabled}
      onVoiceEnabledChange={voice.setVoiceEnabled}
      bannedWords={voice.bannedWords}
      onBannedWordsChange={voice.setBannedWords}
      onCreateProfile={voice.createProfile}
      isCreating={voice.isCreating}
      createError={voice.createError}
    />
  )
}

describe('VoiceProfilePanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.localStorage.clear()
    createVoiceProfile.mockResolvedValue({ voice_profile: PROFILE })
  })

  it('shows the default banned words', () => {
    render(<Harness />)
    const banned = screen.getByLabelText(/banned words/i)
    expect(banned.value).toContain('delve')
    expect(banned.value).toContain('game-changer')
    expect(banned.value).toContain("in today's fast-paced world")
  })

  it('is opt-in: no sample box until the user chooses to add a profile', async () => {
    render(<Harness />)
    expect(screen.queryByLabelText(/^Sample \d$/)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /create voice profile/i })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: /add a voice profile \(optional\)/i }))
    const create = screen.getByRole('button', { name: /create voice profile/i })
    expect(create).toBeDisabled()
    expect(screen.getAllByLabelText(/^Sample \d$/)).toHaveLength(1)

    fireEvent.change(screen.getByLabelText(/^Sample 1$/), {
      target: { value: 'My only post so far.' },
    })
    expect(screen.getByText(/Tip: 3–5 samples are recommended/i)).toBeInTheDocument()

    // One sample is enough to create (confirmation still required).
    fireEvent.click(screen.getByLabelText(/confirm I wrote these posts myself/i))
    expect(create).toBeEnabled()

    // Adding more boxes is optional, up to five.
    fireEvent.click(screen.getByRole('button', { name: /add sample/i }))
    fireEvent.click(screen.getByRole('button', { name: /add sample/i }))
    expect(screen.getAllByLabelText(/^Sample \d$/)).toHaveLength(3)
  })

  it('create stays disabled until confirmation, then sends the samples', async () => {
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: /add a voice profile \(optional\)/i }))
    const create = screen.getByRole('button', { name: /create voice profile/i })

    fireEvent.click(screen.getByRole('button', { name: /add sample/i }))
    fireEvent.click(screen.getByRole('button', { name: /add sample/i }))
    const samples = screen.getAllByLabelText(/^Sample \d$/)
    expect(samples).toHaveLength(3)
    samples.forEach((sample, index) =>
      fireEvent.change(sample, { target: { value: `My post ${index + 1} text.` } }),
    )
    expect(create).toBeDisabled() // confirmation still missing

    fireEvent.click(screen.getByLabelText(/confirm I wrote these posts myself/i))
    expect(create).toBeEnabled()

    fireEvent.click(create)
    expect(await screen.findByLabelText(/profile tone/i)).toHaveValue('Warm and direct')
    expect(createVoiceProfile).toHaveBeenCalledWith({
      samples: ['My post 1 text.', 'My post 2 text.', 'My post 3 text.'],
      confirmed_wrote_samples: true,
    })
    expect(JSON.parse(window.localStorage.getItem('postforge-voice-profile'))).toEqual(PROFILE)
  })

  it('edits persist, can be turned off, and can be deleted', async () => {
    render(<Harness />)
    fireEvent.click(screen.getByRole('button', { name: /add a voice profile \(optional\)/i }))
    const samples = screen.getAllByLabelText(/^Sample \d$/)
    samples.forEach((sample, index) =>
      fireEvent.change(sample, { target: { value: `My post ${index + 1} text.` } }),
    )
    fireEvent.click(screen.getByLabelText(/confirm I wrote these posts myself/i))
    fireEvent.click(screen.getByRole('button', { name: /create voice profile/i }))
    await screen.findByLabelText(/profile tone/i)

    fireEvent.change(screen.getByLabelText(/profile tone/i), {
      target: { value: 'Calm and plain' },
    })
    expect(JSON.parse(window.localStorage.getItem('postforge-voice-profile')).tone).toBe(
      'Calm and plain',
    )

    fireEvent.click(screen.getByLabelText(/use my voice profile/i))
    expect(window.localStorage.getItem('postforge-voice-enabled')).toBe('false')

    fireEvent.click(screen.getByRole('button', { name: /delete voice profile/i }))
    expect(window.localStorage.getItem('postforge-voice-profile')).toBeNull()
    // Back to the collapsed opt-in state: no sample boxes until asked again.
    expect(screen.queryByLabelText(/^Sample \d$/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /add a voice profile \(optional\)/i }))
    expect(screen.getAllByLabelText(/^Sample \d$/)).toHaveLength(1)
  })

  it('edited banned words persist on blur', () => {
    render(<Harness />)
    const banned = screen.getByLabelText(/banned words/i)

    fireEvent.change(banned, { target: { value: 'delve\nrobust' } })
    fireEvent.blur(banned)

    expect(JSON.parse(window.localStorage.getItem('postforge-banned-words'))).toEqual([
      'delve',
      'robust',
    ])
  })
})
