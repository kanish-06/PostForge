import { useEffect, useState } from 'react'
import { getHealth } from './api.js'

export default function App() {
  const [health, setHealth] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    getHealth()
      .then((data) => {
        if (active) setHealth(data)
      })
      .catch((err) => {
        if (active) setError(err.message)
      })
    return () => {
      active = false
    }
  }, [])

  return (
    <main className="app">
      <h1>PostForge</h1>
      <p className="tagline">Turn a blog post into social drafts.</p>
      <section className="status" aria-live="polite">
        {error && <span className="status-error">API unavailable: {error}</span>}
        {!error && !health && <span>Checking API…</span>}
        {health && (
          <span className="status-ok">
            API: {health.status} · v{health.version} · LLM configured: {String(health.llm_configured)}
          </span>
        )}
      </section>
    </main>
  )
}
