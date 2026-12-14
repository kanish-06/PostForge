import {
  POINT_OF_VIEW_OPTIONS,
  TONE_OPTIONS,
  YOUR_TAKE_MAX_CHARS,
} from '../constants.js'
import PlatformPicker from './PlatformPicker.jsx'

export default function SourceForm({
  platforms,
  mode,
  onModeChange,
  url,
  onUrlChange,
  text,
  onTextChange,
  sourceUrl,
  selectedPlatforms,
  onTogglePlatform,
  tone = 'neutral',
  onToneChange = () => {},
  pointOfView = 'summary',
  onPointOfViewChange = () => {},
  yourTake = '',
  onYourTakeChange = () => {},
  onSubmit,
  isSubmitting,
  textInputRef,
}) {
  const trimmedUrl = url.trim()
  const urlLooksValid = /^https?:\/\/\S+$/i.test(trimmedUrl)
  const hasSource = mode === 'url' ? urlLooksValid : text.trim().length > 0
  const canSubmit = hasSource && selectedPlatforms.length > 0 && !isSubmitting

  function handleSubmit(event) {
    event.preventDefault()
    if (!canSubmit) return

    const style = {
      tone,
      point_of_view: pointOfView,
      ...(yourTake.trim() ? { your_take: yourTake.trim() } : {}),
    }

    if (mode === 'url') {
      onSubmit({
        url: trimmedUrl,
        article_text: null,
        source_url: null,
        platforms: selectedPlatforms,
        ...style,
      })
    } else {
      onSubmit({
        url: null,
        article_text: text,
        ...(sourceUrl ? { source_url: sourceUrl } : {}),
        platforms: selectedPlatforms,
        ...style,
      })
    }
  }

  return (
    <form className="source-form" onSubmit={handleSubmit}>
      <fieldset className="mode-picker">
        <legend>Source</legend>
        <label htmlFor="mode-url">
          <input
            id="mode-url"
            type="radio"
            name="source-mode"
            value="url"
            checked={mode === 'url'}
            onChange={() => onModeChange('url')}
          />
          URL
        </label>
        <label htmlFor="mode-text">
          <input
            id="mode-text"
            type="radio"
            name="source-mode"
            value="text"
            checked={mode === 'text'}
            onChange={() => onModeChange('text')}
          />
          Paste article text
        </label>
      </fieldset>

      {mode === 'url' ? (
        <div className="field">
          <label htmlFor="article-url">Article URL</label>
          <input
            id="article-url"
            type="url"
            placeholder="https://example.com/blog/post"
            value={url}
            onChange={(event) => onUrlChange(event.target.value)}
          />
          {trimmedUrl && !urlLooksValid && (
            <p className="field-hint">Enter a URL starting with http:// or https://.</p>
          )}
        </div>
      ) : (
        <div className="field">
          <label htmlFor="article-text">Article text</label>
          <textarea
            id="article-text"
            ref={textInputRef}
            rows={8}
            placeholder="Paste the article text here…"
            value={text}
            onChange={(event) => onTextChange(event.target.value)}
          />
          {sourceUrl && <p className="field-hint">Source URL: {sourceUrl}</p>}
        </div>
      )}

      <PlatformPicker platforms={platforms} selected={selectedPlatforms} onToggle={onTogglePlatform} />

      <div className="field">
        <label htmlFor="tone">Tone</label>
        <select id="tone" value={tone} onChange={(event) => onToneChange(event.target.value)}>
          {TONE_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      <div className="field">
        <label htmlFor="point-of-view">Point of view</label>
        <select
          id="point-of-view"
          value={pointOfView}
          onChange={(event) => onPointOfViewChange(event.target.value)}
        >
          {POINT_OF_VIEW_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      <div className="field">
        <label htmlFor="your-take">Your take (optional)</label>
        <textarea
          id="your-take"
          rows={3}
          maxLength={YOUR_TAKE_MAX_CHARS}
          placeholder="Add your own opinion in a sentence or two…"
          value={yourTake}
          onChange={(event) => onYourTakeChange(event.target.value)}
          aria-describedby="your-take-hint"
        />
        <p className="field-hint" id="your-take-hint">
          {yourTake.length}/{YOUR_TAKE_MAX_CHARS} characters
        </p>
      </div>

      <button type="submit" disabled={!canSubmit}>
        {isSubmitting ? 'Generating…' : 'Generate drafts'}
      </button>
    </form>
  )
}
