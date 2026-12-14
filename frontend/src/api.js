const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api'

export class ApiError extends Error {
  constructor(message, { code = 'UNKNOWN', status = null, details = null, requestId = null } = {}) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.details = details
    this.requestId = requestId
  }
}

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...options,
    })
  } catch (err) {
    throw new ApiError(err?.message || 'Network error', { code: 'NETWORK_ERROR' })
  }

  let body = null
  try {
    body = await response.json()
  } catch {
    body = null
  }

  if (!response.ok) {
    const apiError = body?.error || {}
    throw new ApiError(apiError.message || `Request failed with status ${response.status}`, {
      code: apiError.code || 'UNKNOWN',
      status: response.status,
      details: apiError.details ?? null,
      requestId: apiError.request_id ?? null,
    })
  }

  return body
}

export function getHealth() {
  return request('/health')
}

export function getPlatforms() {
  return request('/platforms')
}

export function generatePosts(payload) {
  return request('/generate', { method: 'POST', body: JSON.stringify(payload) })
}

export function createVoiceProfile(payload) {
  return request('/voice-profile', { method: 'POST', body: JSON.stringify(payload) })
}

export function regeneratePost(payload) {
  return request('/regenerate', { method: 'POST', body: JSON.stringify(payload) })
}
