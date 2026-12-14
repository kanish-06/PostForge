export default function PlatformPicker({ platforms, selected, onToggle }) {
  return (
    <fieldset className="platform-picker">
      <legend>Platforms</legend>
      {platforms.map((platform) => (
        <label key={platform.id} htmlFor={`platform-${platform.id}`}>
          <input
            id={`platform-${platform.id}`}
            type="checkbox"
            checked={selected.includes(platform.id)}
            onChange={(event) => onToggle(platform.id, event.target.checked)}
          />
          {platform.label}
          <span className="platform-limit"> ({platform.max_chars} characters max)</span>
        </label>
      ))}
    </fieldset>
  )
}
