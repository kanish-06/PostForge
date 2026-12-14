import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const styles = readFileSync(join(process.cwd(), 'src', 'styles.css'), 'utf8')

describe('styles', () => {
  it('keeps native controls matching the active theme', () => {
    expect(styles).toContain('color-scheme: light')
    expect(styles).toContain(':root[data-theme="dark"]')
    expect(styles).toMatch(/:root\[data-theme="dark"\]\s*\{[^}]*color-scheme:\s*dark/)
    expect(styles).not.toContain('color-scheme: light dark')
    expect(styles).toMatch(/input,\s*textarea,\s*select,\s*button\s*\{[^}]*color:\s*var\(--text\)/)
  })

  it('defines the colour variables in both themes', () => {
    const lightBlock = styles.split(':root[data-theme="dark"]')[0]
    const darkBlock = styles.split(':root[data-theme="dark"]')[1].split('* {')[0]
    for (const variable of ['--bg', '--surface', '--text', '--border-strong', '--focus']) {
      expect(lightBlock).toContain(`${variable}:`)
      expect(darkBlock).toContain(`${variable}:`)
    }
    // Controls take their colours from the variables, not hard-coded values.
    expect(styles).toMatch(/input\[type="url"\][^{]*\{[^}]*background:\s*var\(--surface\)/)
    expect(styles).toMatch(/select\s*\{[^}]*background:\s*var\(--surface\)|input\[type="url"\][^{]*\{[^}]*background:\s*var\(--surface\)/)
    expect(styles).toMatch(/button\s*\{[^}]*background:\s*var\(--surface\)/)
  })

  it('makes text fields and the draft box full width', () => {
    expect(styles).toMatch(/\.draft-card textarea\s*\{[^}]*width:\s*100%/)
    expect(styles).toMatch(/input\[type="url"\][^{]*\{[^}]*width:\s*100%/)
  })

  it('spaces labels, fields and sections', () => {
    expect(styles).toMatch(/\.field\s*\{[^}]*gap:\s*0\.375rem/)
    expect(styles).toMatch(/\.source-form\s*\{[^}]*gap:\s*1\.25rem/)
    expect(styles).toMatch(/\.app\s*\{[^}]*gap:\s*1\.5rem/)
  })

  it('has visible focus states and a small-screen layout', () => {
    expect(styles).toContain(':focus-visible')
    expect(styles).toContain('@media (max-width: 480px)')
  })
})
