export default function ThemeToggleButton({ isDark, onToggle }) {
  return (
    <button
      type="button"
      className="theme-toggle"
      aria-pressed={isDark}
      aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      onClick={onToggle}
    >
      {isDark ? 'Light mode' : 'Dark mode'}
    </button>
  )
}
