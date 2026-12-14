import { useEffect, useState } from 'react'
import { createVoiceProfile } from '../api.js'
import {
  BANNED_WORDS_STORAGE_KEY,
  DEFAULT_BANNED_WORDS,
  VOICE_ENABLED_STORAGE_KEY,
  VOICE_PROFILE_STORAGE_KEY,
} from '../constants.js'

const PROFILE_LIST_FIELDS = [
  'formatting_habits',
  'typical_openings',
  'typical_endings',
  'favoured_words',
]
const PROFILE_STRING_FIELDS = ['tone', 'sentence_length', 'emoji_use', 'hashtag_use']

function isValidProfile(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false
  return (
    PROFILE_STRING_FIELDS.every((field) => typeof value[field] === 'string') &&
    PROFILE_LIST_FIELDS.every(
      (field) => Array.isArray(value[field]) && value[field].every((item) => typeof item === 'string'),
    )
  )
}

function loadJson(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key)
    return raw === null ? fallback : JSON.parse(raw)
  } catch {
    return fallback
  }
}

function loadProfile() {
  const stored = loadJson(VOICE_PROFILE_STORAGE_KEY, null)
  return isValidProfile(stored) ? stored : null
}

function loadBannedWords() {
  const stored = loadJson(BANNED_WORDS_STORAGE_KEY, null)
  return Array.isArray(stored) && stored.every((item) => typeof item === 'string')
    ? stored
    : [...DEFAULT_BANNED_WORDS]
}

function loadVoiceEnabled() {
  try {
    return window.localStorage.getItem(VOICE_ENABLED_STORAGE_KEY) !== 'false'
  } catch {
    return true
  }
}

function store(key, value) {
  try {
    if (value === null) window.localStorage.removeItem(key)
    else window.localStorage.setItem(key, value)
  } catch {
    // Storage unavailable (e.g. privacy mode); keep using in-memory state.
  }
}

export default function useVoiceProfile() {
  const [profile, setProfile] = useState(loadProfile)
  const [bannedWords, setBannedWords] = useState(loadBannedWords)
  const [voiceEnabled, setVoiceEnabled] = useState(loadVoiceEnabled)
  const [isCreating, setIsCreating] = useState(false)
  const [createError, setCreateError] = useState(null)

  useEffect(() => {
    store(VOICE_PROFILE_STORAGE_KEY, profile === null ? null : JSON.stringify(profile))
  }, [profile])

  useEffect(() => {
    store(BANNED_WORDS_STORAGE_KEY, JSON.stringify(bannedWords))
  }, [bannedWords])

  useEffect(() => {
    store(VOICE_ENABLED_STORAGE_KEY, String(voiceEnabled))
  }, [voiceEnabled])

  async function createProfile(samples) {
    setIsCreating(true)
    setCreateError(null)
    try {
      const data = await createVoiceProfile({
        samples,
        confirmed_wrote_samples: true,
      })
      setProfile(data.voice_profile)
      setVoiceEnabled(true)
      return data.voice_profile
    } catch (err) {
      setCreateError(err)
      throw err
    } finally {
      setIsCreating(false)
    }
  }

  function updateProfile(patch) {
    setProfile((current) => (current ? { ...current, ...patch } : current))
  }

  function deleteProfile() {
    setProfile(null)
  }

  return {
    profile,
    bannedWords,
    setBannedWords,
    voiceEnabled,
    setVoiceEnabled,
    isCreating,
    createError,
    createProfile,
    updateProfile,
    deleteProfile,
  }
}
