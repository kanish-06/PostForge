import { useEffect, useState } from 'react'
import {
  DEFAULT_BANNED_WORDS,
  VOICE_SAMPLES_MAX,
  VOICE_SAMPLES_MAX_TOTAL_CHARS,
  VOICE_SAMPLES_MIN,
} from '../constants.js'

function linesToList(text) {
  return text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean)
}

function ProfileListField({ id, label, value, onChange }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <textarea
        id={id}
        rows={3}
        value={value.join('\n')}
        onChange={(event) => onChange(linesToList(event.target.value))}
      />
    </div>
  )
}

export default function VoiceProfilePanel({
  profile,
  onProfileChange,
  onDeleteProfile,
  voiceEnabled,
  onVoiceEnabledChange,
  bannedWords,
  onBannedWordsChange,
  onCreateProfile,
  isCreating,
  createError,
}) {
  const [samples, setSamples] = useState(Array(VOICE_SAMPLES_MIN).fill(''))
  const [confirmed, setConfirmed] = useState(false)
  // The whole feature is opt-in: setup/editor stay collapsed until asked.
  const [showSetup, setShowSetup] = useState(false)
  const [showEditor, setShowEditor] = useState(false)
  const [bannedText, setBannedText] = useState(bannedWords.join('\n'))

  useEffect(() => {
    setBannedText(bannedWords.join('\n'))
  }, [bannedWords])

  const trimmedSamples = samples.map((sample) => sample.trim()).filter(Boolean)
  const totalChars = trimmedSamples.reduce((sum, sample) => sum + sample.length, 0)
  const canCreate =
    trimmedSamples.length >= VOICE_SAMPLES_MIN &&
    trimmedSamples.length <= VOICE_SAMPLES_MAX &&
    totalChars <= VOICE_SAMPLES_MAX_TOTAL_CHARS &&
    confirmed &&
    !isCreating

  function updateSample(index, value) {
    setSamples((current) => current.map((sample, i) => (i === index ? value : sample)))
  }

  function commitBannedWords() {
    onBannedWordsChange(linesToList(bannedText))
  }

  function resetBannedWords() {
    onBannedWordsChange([...DEFAULT_BANNED_WORDS])
  }

  async function handleCreate(event) {
    event.preventDefault()
    if (!canCreate) return
    try {
      await onCreateProfile(trimmedSamples)
      setShowEditor(true)
    } catch {
      // createError is shown below.
    }
  }

  return (
    <section className="voice-panel" aria-labelledby="voice-profile-heading">
      <h2 id="voice-profile-heading">Voice profile</h2>
      <p className="field-hint">
        Optional: paste one or more of your own posts and we’ll describe your style (tone,
        sentence length, formatting, openings, endings). 3–5 samples are recommended for
        better results. The profile is saved only in this browser.
      </p>

      {createError && (
        <p className="draft-error" role="alert">
          {createError.message}
        </p>
      )}

      {!profile && !showSetup && (
        <button type="button" onClick={() => setShowSetup(true)}>
          Add a voice profile (optional)
        </button>
      )}

      {!profile && showSetup && (
        <form className="voice-create-form" onSubmit={handleCreate}>
          {samples.map((sample, index) => (
            <div className="field" key={index}>
              <label htmlFor={`voice-sample-${index + 1}`}>Sample {index + 1}</label>
              <textarea
                id={`voice-sample-${index + 1}`}
                rows={4}
                value={sample}
                onChange={(event) => updateSample(index, event.target.value)}
              />
              {samples.length > VOICE_SAMPLES_MIN && (
                <button
                  type="button"
                  onClick={() => setSamples((current) => current.filter((_, i) => i !== index))}
                >
                  Remove sample {index + 1}
                </button>
              )}
            </div>
          ))}

          {samples.length < VOICE_SAMPLES_MAX && (
            <button
              type="button"
              onClick={() => setSamples((current) => [...current, ''])}
            >
              Add sample
            </button>
          )}

          <p className="field-hint">
            {totalChars}/{VOICE_SAMPLES_MAX_TOTAL_CHARS} characters
          </p>

          {trimmedSamples.length < 3 && (
            <p className="field-hint">
              Tip: 3–5 samples are recommended for better results — add{' '}
              {3 - trimmedSamples.length > 1
                ? `${3 - trimmedSamples.length} more`
                : 'one more'}{' '}
              sample{3 - trimmedSamples.length > 1 ? 's' : ''} if you like.
            </p>
          )}

          <label htmlFor="voice-confirm" className="checkbox-label">
            <input
              id="voice-confirm"
              type="checkbox"
              checked={confirmed}
              onChange={(event) => setConfirmed(event.target.checked)}
            />
            I confirm I wrote these posts myself
          </label>

          <button type="submit" disabled={!canCreate}>
            {isCreating ? 'Creating profile…' : 'Create voice profile'}
          </button>
          <button
            type="button"
            onClick={() => {
              setShowSetup(false)
              setSamples(Array(VOICE_SAMPLES_MIN).fill(''))
              setConfirmed(false)
            }}
          >
            Cancel
          </button>
        </form>
      )}

      {profile && (
        <>
          <label htmlFor="voice-enabled" className="checkbox-label">
            <input
              id="voice-enabled"
              type="checkbox"
              checked={voiceEnabled}
              onChange={(event) => onVoiceEnabledChange(event.target.checked)}
            />
            Use my voice profile
          </label>
          <button type="button" onClick={() => setShowEditor((v) => !v)}>
            {showEditor ? 'Hide profile' : 'Edit profile'}
          </button>
          {showEditor && (
            <form className="voice-edit-form" onSubmit={(event) => event.preventDefault()}>

          <div className="field">
            <label htmlFor="voice-tone">Profile tone</label>
            <input
              id="voice-tone"
              type="text"
              value={profile.tone}
              onChange={(event) => onProfileChange({ tone: event.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor="voice-sentence-length">Sentence length</label>
            <input
              id="voice-sentence-length"
              type="text"
              value={profile.sentence_length}
              onChange={(event) => onProfileChange({ sentence_length: event.target.value })}
            />
          </div>

          <ProfileListField
            id="voice-formatting"
            label="Formatting habits (one per line)"
            value={profile.formatting_habits}
            onChange={(value) => onProfileChange({ formatting_habits: value })}
          />

          <div className="field">
            <label htmlFor="voice-emoji">Emoji use</label>
            <input
              id="voice-emoji"
              type="text"
              value={profile.emoji_use}
              onChange={(event) => onProfileChange({ emoji_use: event.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor="voice-hashtags">Hashtag use</label>
            <input
              id="voice-hashtags"
              type="text"
              value={profile.hashtag_use}
              onChange={(event) => onProfileChange({ hashtag_use: event.target.value })}
            />
          </div>

          <ProfileListField
            id="voice-openings"
            label="Typical openings (one per line)"
            value={profile.typical_openings}
            onChange={(value) => onProfileChange({ typical_openings: value })}
          />

          <ProfileListField
            id="voice-endings"
            label="Typical endings (one per line)"
            value={profile.typical_endings}
            onChange={(value) => onProfileChange({ typical_endings: value })}
          />

          <ProfileListField
            id="voice-favoured-words"
            label="Favoured words (one per line)"
            value={profile.favoured_words}
            onChange={(value) => onProfileChange({ favoured_words: value })}
          />

              <button
                type="button"
                onClick={() => {
                  setSamples(Array(VOICE_SAMPLES_MIN).fill(''))
                  setConfirmed(false)
                  setShowSetup(false)
                  setShowEditor(false)
                  onDeleteProfile()
                }}
              >
                Delete voice profile
              </button>
            </form>
          )}
        </>
      )}

      <div className="voice-banned">
        <div className="field">
          <label htmlFor="banned-words">Banned words (one per line)</label>
          <textarea
            id="banned-words"
            rows={4}
            value={bannedText}
            onChange={(event) => setBannedText(event.target.value)}
            onBlur={commitBannedWords}
          />
          <p className="field-hint">Drafts containing these words are repaired once, then flagged if they remain.</p>
        </div>
        <button type="button" onClick={resetBannedWords}>
          Reset banned words to defaults
        </button>
      </div>
    </section>
  )
}
