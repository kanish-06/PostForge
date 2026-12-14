import { useState } from 'react'
import { generatePosts, regeneratePost } from '../api.js'

export default function useDrafts() {
  const [articleText, setArticleText] = useState('')
  const [articleInfo, setArticleInfo] = useState(null)
  const [sourceUrl, setSourceUrl] = useState('')
  const [drafts, setDrafts] = useState([])
  const [platformErrors, setPlatformErrors] = useState([])
  const [generationError, setGenerationError] = useState(null)
  const [isGenerating, setIsGenerating] = useState(false)
  const [regeneratingPlatforms, setRegeneratingPlatforms] = useState([])
  const [regenerateErrors, setRegenerateErrors] = useState({})
  // Tone/point-of-view/your-take from the generate request, replayed on regenerate.
  const [styleSettings, setStyleSettings] = useState({
    tone: 'neutral',
    point_of_view: 'summary',
    your_take: null,
    voice_profile: null,
    banned_words: undefined,
  })

  async function generate(payload) {
    setIsGenerating(true)
    setGenerationError(null)
    try {
      const data = await generatePosts(payload)
      setStyleSettings({
        tone: payload.tone || 'neutral',
        point_of_view: payload.point_of_view || 'summary',
        your_take: payload.your_take || null,
        voice_profile: payload.voice_profile || null,
        banned_words: payload.banned_words,
      })
      setArticleText(data.article?.text || '')
      setArticleInfo(data.article || null)
      setSourceUrl(data.source?.url || payload.source_url || payload.url || '')
      setDrafts(data.drafts || [])
      setPlatformErrors(data.errors || [])
      return data
    } catch (err) {
      setGenerationError(err)
      throw err
    } finally {
      setIsGenerating(false)
    }
  }

  async function regenerateDraft(platform) {
    const current = drafts.find((draft) => draft.platform === platform)
    if (!current || regeneratingPlatforms.includes(platform)) return

    setRegeneratingPlatforms((prev) => [...prev, platform])
    setRegenerateErrors((prev) => {
      const next = { ...prev }
      delete next[platform]
      return next
    })

    try {
      const data = await regeneratePost({
        article_text: articleText,
        platform,
        source_url: sourceUrl || null,
        previous_draft: current.text,
        tone: styleSettings.tone,
        point_of_view: styleSettings.point_of_view,
        ...(styleSettings.your_take ? { your_take: styleSettings.your_take } : {}),
        ...(styleSettings.voice_profile ? { voice_profile: styleSettings.voice_profile } : {}),
        ...(styleSettings.banned_words !== undefined
          ? { banned_words: styleSettings.banned_words }
          : {}),
      })
      const fresh = data.draft
      // Replace only this platform's draft; other entries keep their identity.
      setDrafts((prev) =>
        prev.map((draft) => (draft.platform === platform ? { ...draft, ...fresh } : draft)),
      )
    } catch (err) {
      // Keep the old draft; surface the error on its card only.
      setRegenerateErrors((prev) => ({ ...prev, [platform]: err }))
    } finally {
      setRegeneratingPlatforms((prev) => prev.filter((item) => item !== platform))
    }
  }

  function updateDraftText(platform, text) {
    setDrafts((current) =>
      current.map((draft) => (draft.platform === platform ? { ...draft, text } : draft)),
    )
  }

  return {
    articleText,
    articleInfo,
    sourceUrl,
    drafts,
    platformErrors,
    generationError,
    isGenerating,
    regeneratingPlatforms,
    regenerateErrors,
    generate,
    regenerateDraft,
    updateDraftText,
  }
}
