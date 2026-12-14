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
  const count = draft.text.length
  const overLimit = limit != null && count > limit
  const textareaId = `draft-${draft.platform}`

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

      {draft.hashtags?.length > 0 && <p className="draft-hashtags">{draft.hashtags.join(' ')}</p>}
      {draft.warnings?.length > 0 && (
        <p className="draft-warnings">{draft.warnings.join(' ')}</p>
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
