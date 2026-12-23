/** The few Telegram Mini App features we use. Everything is a no-op in a normal browser. */

type Haptic = {
  impactOccurred(style: 'light' | 'medium'): void
  notificationOccurred(type: 'success' | 'error' | 'warning'): void
}
type LocationManager = {
  isInited: boolean
  isLocationAvailable: boolean
  init(cb?: () => void): void
  openSettings(): void
  getLocation(cb: (data: { latitude: number; longitude: number; horizontal_accuracy?: number } | null) => void): void
}
type WebApp = {
  initData: string
  colorScheme: 'light' | 'dark'
  ready(): void
  expand(): void
  close(): void
  openLink(url: string): void
  isVersionAtLeast(version: string): boolean
  setHeaderColor?(color: string): void
  setBackgroundColor?(color: string): void
  onEvent(event: 'themeChanged', cb: () => void): void
  BackButton: { show(): void; hide(): void; onClick(cb: () => void): void; offClick(cb: () => void): void }
  HapticFeedback: Haptic
  LocationManager?: LocationManager
}

declare global {
  interface Window {
    Telegram?: { WebApp: WebApp }
  }
}

export const webApp = () => window.Telegram?.WebApp

/** Signed login data. Empty when the page was not opened by Telegram. */
export const initData = () => webApp()?.initData ?? ''

const supports = (version: string) => webApp()?.isVersionAtLeast(version) ?? false

function applyTheme() {
  const app = webApp()
  const dark = app?.initData ? app.colorScheme === 'dark' : window.matchMedia?.('(prefers-color-scheme: dark)').matches
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  if (!app?.initData || !supports('6.1')) return
  const page = getComputedStyle(document.documentElement).getPropertyValue('--c-page').trim()
  if (!page) return
  app.setHeaderColor?.(page)
  app.setBackgroundColor?.(page)
}

export function startTelegram() {
  applyTheme()
  const app = webApp()
  if (!app?.initData) return
  app.ready()
  app.expand()
  app.onEvent('themeChanged', applyTheme)
}

export function haptic(kind: 'tap' | 'success' | 'error') {
  if (!supports('6.1')) return
  const feedback = webApp()!.HapticFeedback
  if (kind === 'tap') feedback.impactOccurred('light')
  else feedback.notificationOccurred(kind)
}

export function openExternal(url: string) {
  const app = webApp()
  if (app?.initData) app.openLink(url)
  else window.open(url, '_blank', 'noopener')
}

/** Telegram's own location permission page for this bot. Must be called from a tap. */
export function openLocationSettings() {
  if (supports('8.0')) webApp()?.LocationManager?.openSettings()
}

export type Position = { latitude: number; longitude: number; accuracy: number | null }

function browserPosition(): Promise<Position> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) return reject(new Error('unsupported'))
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ latitude: coords.latitude, longitude: coords.longitude, accuracy: coords.accuracy }),
      reject,
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 5_000 },
    )
  })
}

function telegramPosition(manager: LocationManager): Promise<Position> {
  return new Promise((resolve, reject) => {
    const read = () => {
      if (!manager.isLocationAvailable) return reject(new Error('unavailable'))
      manager.getLocation((data) =>
        data
          ? resolve({ latitude: data.latitude, longitude: data.longitude, accuracy: data.horizontal_accuracy ?? null })
          : reject(new Error('denied')),
      )
    }
    if (manager.isInited) read()
    else manager.init(read)
  })
}

/** GPS position; older Telegram versions fall back to the browser API. */
export async function currentPosition(): Promise<Position> {
  const manager = supports('8.0') ? webApp()?.LocationManager : undefined
  if (manager) {
    try {
      return await telegramPosition(manager)
    } catch {
      // Some clients have the manager but no permission for it: try the browser.
    }
  }
  return browserPosition()
}
