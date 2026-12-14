import { useCallback, useEffect, useRef, useState } from 'react'
import { getHealth, getPlatforms } from './api.js'
import { FALLBACK_CODES, FALLBACK_PLATFORMS } from './constants.js'
import ArticleNotice from './components/ArticleNotice.jsx'
import DraftCard from './components/DraftCard.jsx'
import ErrorBanner from './components/ErrorBanner.jsx'
import SourceForm from './components/SourceForm.jsx'
import ThemeToggleButton from './components/ThemeToggleButton.jsx'
import VoiceProfilePanel from './components/VoiceProfilePanel.jsx'
import useDrafts from './hooks/useDrafts.js'
import useVoiceProfile from './hooks/useVoiceProfile.js'
import useTheme from './hooks/useTheme.js'

export default function App() {
  const [health, setHealth] = useState(null)
  const [healthError, setHealthError] = useState('')
  const [platforms, setPlatforms] = useState(FALLBACK_PLATFORMS)

  const [mode, setMode] = useState('url')
  const [url, setUrl] = useState('')
  const [text, setText] = useState('')
  const [sourceUrl, setSourceUrl] = useState('')
  const [selectedPlatforms, setSelectedPlatforms] = useState(['x'])
  const [tone, setTone] = useState('neutral')
  const [pointOfView, setPointOfView] = useState('summary')
  const [yourTake, setYourTake] = useState('')
  const textInputRef = useRef(null)
  const focusTextOnMode = useRef(false)

  const draftsState = useDrafts()
  const voice = useVoiceProfile()
  const { isDark, toggleTheme } = useTheme()

  useEffect(() => {
    let active = true
    getHealth()
      .then((data) => {
        if (active) setHealth(data)
      })
      .catch((err) => {
        if (active) setHealthError(err.message)
      })
    getPlatforms()
      .then((data) => {
        if (active && data?.platforms?.length) setPlatforms(data.platforms)
      })
      .catch(() => {
        // Keep the fallback platform metadata.
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (mode === 'text' && focusTextOnMode.current) {
      focusTextOnMode.current = false
      textInputRef.current?.focus()
    }
  }, [mode])

  const togglePlatform = useCallback((id, checked) => {
    setSelectedPlatforms((current) =>
      checked ? [...current, id] : current.filter((item) => item !== id),
    )
  }, [])

  async function handleSubmit(payload) {
    const enriched = {
      ...payload,
      ...(voice.voiceEnabled && voice.profile ? { voice_profile: voice.profile } : {}),
      banned_words: voice.bannedWords,
    }
    try {
      await draftsState.generate(enriched)
    } catch (err) {
      const isFallback =
        err?.details?.fallback === 'paste_text' || FALLBACK_CODES.includes(err?.code)
      if (isFallback) {
        // Keep the typed URL as source_url, switch to text mode, focus the textarea.
        setSourceUrl(payload.url || url)
        focusTextOnMode.current = true
        setMode('text')
      }
    }
  }

  return (
    <main className="app">
      <header className="app-header">
        <h1>PostForge</h1>
        <ThemeToggleButton isDark={isDark} onToggle={toggleTheme} />
      </header>
      <p className="tagline">Turn a blog post into social drafts.</p>
      <section className="status" aria-live="polite">
        {healthError && <span className="status-error">API unavailable: {healthError}</span>}
        {!healthError && !health && <span>Checking API…</span>}
        {health && (
          <span className="status-ok">
            API: {health.status} · v{health.version} · LLM configured: {String(health.llm_configured)}
          </span>
        )}
      </section>

      <ErrorBanner error={draftsState.generationError} />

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

      <SourceForm
        platforms={platforms}
        mode={mode}
        onModeChange={setMode}
        url={url}
        onUrlChange={setUrl}
        text={text}
        onTextChange={setText}
        sourceUrl={sourceUrl}
        selectedPlatforms={selectedPlatforms}
        onTogglePlatform={togglePlatform}
        tone={tone}
        onToneChange={setTone}
        pointOfView={pointOfView}
        onPointOfViewChange={setPointOfView}
        yourTake={yourTake}
        onYourTakeChange={setYourTake}
        onSubmit={handleSubmit}
        isSubmitting={draftsState.isGenerating}
        textInputRef={textInputRef}
      />

      <ArticleNotice article={draftsState.articleInfo} />

      {draftsState.platformErrors.length > 0 && (
        <ul className="platform-errors">
          {draftsState.platformErrors.map((err) => (
            <li key={err.platform}>
              {err.platform}: {err.message}
            </li>
          ))}
        </ul>
      )}

      {draftsState.drafts.length > 0 && (
        <section className="draft-list">
          {draftsState.drafts.map((draft) => (
            <DraftCard
              key={draft.platform}
              draft={draft}
              label={platforms.find((p) => p.id === draft.platform)?.label}
              onTextChange={draftsState.updateDraftText}
              error={draftsState.regenerateErrors[draft.platform]}
              isRegenerating={draftsState.regeneratingPlatforms.includes(draft.platform)}
              onRegenerate={draftsState.regenerateDraft}
            />
          ))}
        </section>
      )}
    </main>
  )
}
