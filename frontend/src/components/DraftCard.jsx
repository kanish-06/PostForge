import CopyButton from './CopyButton.jsx'

export default function DraftCard({
  draft,
  label,
  onTextChange,
  error,
  onRegenerate,
  isRegenerating,
}) {
  const limit = draft.limit
  // The count and the copied text are both exactly draft.text, so they
  // always match; hashtags shown are derived from that same text.
  const count = draft.text.length
  const overLimit = limit != null && count > limit
  const textareaId = `draft-${draft.platform}`
  const hashtagsInText = []
  const seenHashtags = new Set()
  for (const hashtag of draft.text.match(/#[\p{L}\p{N}_]+/gu) || []) {
    const key = hashtag.toLowerCase()
    if (!seenHashtags.has(key)) {
      seenHashtags.add(key)
      hashtagsInText.push(hashtag)
    }
  }

  return (
    <article className="draft-card" aria-busy={isRegenerating || undefined}>
      <header className="draft-header">
        <h2>{label || draft.platform}</h2>
        <span className={overLimit ? 'char-count over-limit' : 'char-count'}>
          {count} / {limit} characters{overLimit ? ' — over limit' : ''}
        </span>
      </header>

      <label htmlFor={textareaId}>Draft for {label || draft.platform}</label>
      <textarea
        id={textareaId}
        rows={6}
        value={draft.text}
        onChange={(event) => onTextChange(draft.platform, event.target.value)}
      />

      {hashtagsInText.length > 0 && <p className="draft-hashtags">{hashtagsInText.join(' ')}</p>}
      {draft.warnings?.length > 0 && (
        <p className="draft-warnings">
          {draft.warnings
            .map((warning) =>
              warning === 'BANNED_WORD_PRESENT' ? 'Contains a banned word' : warning,
            )
            .join(' · ')}
        </p>
      )}
      {error && (
        <p className="draft-error" role="alert">
          {typeof error === 'string' ? error : error.message}
        </p>
      )}

      <div className="draft-actions">
        <CopyButton text={draft.text} />
        {onRegenerate && (
          <button
            type="button"
            className="regenerate-button"
            disabled={isRegenerating}
            onClick={() => onRegenerate(draft.platform)}
          >
            {isRegenerating ? 'Regenerating…' : 'Regenerate'}
          </button>
        )}
      </div>
    </article>
  )
}
