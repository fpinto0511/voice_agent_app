import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { PitchLines } from './PitchLines'

describe('PitchLines', () => {
  it('is decorative: hidden from assistive technology', () => {
    render(<PitchLines />)
    expect(screen.getByTestId('pitch')).toHaveAttribute('aria-hidden', 'true')
  })

  it('draws the outline, halfway line, centre circle and both penalty and goal boxes', () => {
    render(<PitchLines />)
    expect(screen.getByTestId('pitch').querySelectorAll('path[data-line]')).toHaveLength(7)
  })

  it('lets every line draw itself (pathLength 1 for the dash animation)', () => {
    render(<PitchLines />)
    screen.getByTestId('pitch').querySelectorAll('path[data-line]').forEach((line) => {
      expect(line).toHaveAttribute('pathLength', '1')
    })
  })

  it('has no ball, only the pitch, even when motion is allowed', () => {
    window.matchMedia = vi.fn(() => ({ matches: false })) as never
    render(<PitchLines />)
    expect(screen.getByTestId('pitch').querySelector('animateMotion, circle:not([data-line])')).toBeNull()
  })
})
