import { act, fireEvent } from '@testing-library/react'

/** Puts the pointer over a Recharts chart. Recharts reads the pointer on the next frame, so this waits one. */
export const hoverChart = (container: HTMLElement) =>
  act(async () => {
    const chart = container.querySelector('.recharts-wrapper')!
    fireEvent.mouseEnter(chart, { clientX: 150, clientY: 100 })
    fireEvent.mouseMove(chart, { clientX: 150, clientY: 100 })
    await new Promise((resolve) => setTimeout(resolve, 100))
  })
