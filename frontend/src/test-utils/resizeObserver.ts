// Recharts draws nothing until its container reports a size through ResizeObserver, which jsdom lacks.
// This stand-in reports 600 x 280 as soon as it is asked to observe.
export function installFakeResizeObserver() {
  window.ResizeObserver = class {
    callback: ResizeObserverCallback
    constructor(callback: ResizeObserverCallback) {
      this.callback = callback
    }
    observe(target: Element) {
      const size = { inlineSize: 600, blockSize: 280 }
      const entry = { target, contentRect: { width: 600, height: 280 }, borderBoxSize: [size], contentBoxSize: [size] }
      this.callback([entry as unknown as ResizeObserverEntry], this)
    }
    unobserve() {}
    disconnect() {}
  }
}
