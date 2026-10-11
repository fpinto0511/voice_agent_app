// A fake microphone for tests: getUserMedia plus a MediaRecorder that records one tiny blob.
import { vi } from 'vitest'

export class FakeMediaRecorder {
  static instances: FakeMediaRecorder[] = []
  static isTypeSupported = vi.fn((_type: string) => true)

  state: 'inactive' | 'recording' = 'inactive'
  mimeType: string
  ondataavailable: ((event: { data: Blob }) => void) | null = null
  onstop: (() => void) | null = null
  options?: { mimeType?: string }

  constructor(_stream: unknown, options?: { mimeType?: string }) {
    this.options = options
    this.mimeType = options?.mimeType ?? 'audio/webm'
    FakeMediaRecorder.instances.push(this)
  }

  start() {
    this.state = 'recording'
  }

  stop() {
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(['audio'], { type: this.mimeType }) })
    this.onstop?.()
  }
}

/** Installs the fakes; call `removeFakeMic()` in afterEach. */
export function installFakeMic() {
  FakeMediaRecorder.instances = []
  FakeMediaRecorder.isTypeSupported.mockImplementation(() => true)
  const track = { stop: vi.fn() }
  const getUserMedia = vi.fn().mockResolvedValue({ getTracks: () => [track] })
  vi.stubGlobal('MediaRecorder', FakeMediaRecorder)
  Object.defineProperty(navigator, 'mediaDevices', { value: { getUserMedia }, configurable: true })
  return { getUserMedia, track }
}

export function removeFakeMic() {
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'mediaDevices')
}
