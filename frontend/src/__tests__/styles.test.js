import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

const styles = readFileSync(join(process.cwd(), 'src', 'styles.css'), 'utf8')

describe('styles', () => {
  it('keeps native controls light on the light page', () => {
    expect(styles).toContain('color-scheme: light')
    expect(styles).not.toContain('color-scheme: light dark')
    expect(styles).toMatch(/input,\s*textarea,\s*button\s*\{[^}]*color:\s*#1c1c1e/)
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
