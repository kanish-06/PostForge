export default function ArticleNotice({ article }) {
  if (!article) return null
  const warnings = article.warnings || []
  if (!article.condensed && warnings.length === 0) return null

  return (
    <div className="article-notice" role="status">
      {article.condensed && (
        <p>
          This article was long, so we condensed it to key points. Check the drafts against the
          original before posting.
        </p>
      )}
      {warnings.includes('ARTICLE_TRUNCATED') && (
        <p>The article was too long and was truncated to the key points shown.</p>
      )}
    </div>
  )
}
