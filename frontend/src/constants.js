// Fallback platform metadata, used if GET /api/platforms is unavailable.
// The API response is the source of truth when it loads.
export const FALLBACK_PLATFORMS = [
  { id: 'x', label: 'X', max_chars: 280, target_chars: [180, 260], hashtags: [1, 2] },
  { id: 'linkedin', label: 'LinkedIn', max_chars: 3000, target_chars: [800, 1300], hashtags: [3, 5] },
  { id: 'instagram', label: 'Instagram', max_chars: 2200, target_chars: [500, 1200], hashtags: [5, 8] },
]

export const COPY_RESET_MS = 2000

export const THEME_STORAGE_KEY = 'postforge-theme'

export const FALLBACK_CODES = ['SCRAPE_BLOCKED', 'SCRAPE_EMPTY', 'SCRAPE_NOT_FOUND']

export const TONE_OPTIONS = [
  { value: 'neutral', label: 'Neutral' },
  { value: 'casual', label: 'Casual' },
  { value: 'professional', label: 'Professional' },
  { value: 'story', label: 'Story' },
  { value: 'opinionated', label: 'Opinionated' },
]

export const POINT_OF_VIEW_OPTIONS = [
  { value: 'summary', label: 'Summarize the article' },
  { value: 'own', label: 'I wrote this' },
  { value: 'shared', label: "I'm sharing someone else's article" },
]

export const YOUR_TAKE_MAX_CHARS = 500

export const DEFAULT_BANNED_WORDS = [
  'delve',
  'game-changer',
  'unlock',
  'leverage',
  'seamless',
  'elevate',
  "in today's fast-paced world",
]

export const VOICE_PROFILE_STORAGE_KEY = 'postforge-voice-profile'
export const BANNED_WORDS_STORAGE_KEY = 'postforge-banned-words'
export const VOICE_ENABLED_STORAGE_KEY = 'postforge-voice-enabled'
export const VOICE_SAMPLES_MIN = 1
export const VOICE_SAMPLES_MAX = 5
export const VOICE_SAMPLES_MAX_TOTAL_CHARS = 10_000
