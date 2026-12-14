export default function ErrorBanner({ error }) {
  if (!error) return null
  const message = typeof error === 'string' ? error : error.message

  return (
    <div className="error-banner" role="alert">
      {message}
    </div>
  )
}
